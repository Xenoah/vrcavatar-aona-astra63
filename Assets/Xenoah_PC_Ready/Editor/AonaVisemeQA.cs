#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
using Object = UnityEngine.Object;

// Offline checks on an isolated LocalTest instance. No SDK build or publisher.
public static class AonaVisemeQA
{
    const string Output = "Proof/unity/";
    const float Epsilon = 0.000001f; // one micrometre, in metres

    static void Require(bool ok, string message)
    {
        if (!ok) throw new InvalidOperationException(message);
    }

    // Inspect uncompressed sRGB atlas samples, avoiding texture importer changes.
    // The selected inner-wall swatches exclude the tongue root's shared colors.
    static int[] ReadRegions(SkinnedMeshRenderer face)
    {
        string path=AssetDatabase.GetAssetPath(face.sharedMaterial.GetTexture("_MainTex"));
        var tx = new Texture2D(2,2,TextureFormat.RGBA32,false,true);
        try
        {
            Require(tx.LoadImage(File.ReadAllBytes(path)), "Cannot open face texture");
            var pixels=tx.GetPixels32();
            return face.sharedMesh.uv.Select(uv => {
                int x=Mathf.Clamp(Mathf.FloorToInt(uv.x*tx.width),0,tx.width-1);
                int y=Mathf.Clamp(Mathf.FloorToInt(uv.y*tx.height),0,tx.height-1);
                var p=pixels[y*tx.width+x];
                switch ((p.r<<16)|(p.g<<8)|p.b)
                {
                    case 0xFFF9F0: case 0xE3CCBE: return 1; // upper and lower teeth
                    case 0xE98074: case 0xBE5557: return 2; // tongue blade
                    case 0x8A4547: return 3; // inner wall, excluding the adjoining lip fold
                    case 0x461E27: case 0x603137: return 4; // inner lip
                    default: return 0;
                }
            }).ToArray();
        }
        finally { Object.DestroyImmediate(tx); }
    }

    public static void Check()
    {
        Require(Application.isBatchMode,"Use in a dedicated batch process");
        var scene=EditorSceneManager.OpenScene("Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity");
        var source=scene.GetRootGameObjects().Single(x=>x.GetComponent<VRCAvatarDescriptor>());
        var go=Object.Instantiate(source);
        var baked=new Mesh();
        try
        {
            var desc=go.GetComponent<VRCAvatarDescriptor>();
            var face=desc.VisemeSkinnedMesh;
            var renderers=go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            Require(desc.lipSync.ToString()=="VisemeBlendShape","Wrong lip sync mode: "+desc.lipSync);
            Require(face && face.name=="Face" && face.enabled && face.gameObject.activeInHierarchy &&
                face.transform.IsChildOf(go.transform),"Inactive or disconnected Face renderer");
            var names="sil PP FF TH DD kk CH SS nn RR aa E ih oh ou".Split(' ').Select(v=>"vrc.v_"+v).ToArray();
            Require(desc.VisemeBlendShapes.SequenceEqual(names),"Wrong SDK viseme names or slot order");
            var mesh=face.sharedMesh;
            var ids=names.Select(mesh.GetBlendShapeIndex).ToArray();
            Require(ids.All(k=>k>=0) && renderers.Where(r=>r!=face).All(r=>
                names.All(n=>r.sharedMesh.GetBlendShapeIndex(n)<0)),"Viseme renderer mismatch");
            var regions=ReadRegions(face);
            var labels=new[]{"teeth","tongue_blade","inner_wall","inner_lip"};
            var groups=Enumerable.Range(1,4).Select(k=>
                Enumerable.Range(0,regions.Length).Where(i=>regions[i]==k).ToArray()).ToArray();
            Require(groups.All(g=>g.Length>0),"Missing oral region in the face atlas");
            Require(Enumerable.Range(0,mesh.blendShapeCount).All(k=>face.GetBlendShapeWeight(k)==0),
                "Unexpected initial blend weights");
            Vector3[] Bake()
            {
                face.BakeMesh(baked);
                return baked.vertices.Select(face.transform.TransformPoint).ToArray();
            }
            var neutral=Bake();
            float Peak(Vector3[] a,Vector3[] b) => a.Zip(b,Vector3.Distance).Max();
            var version=UnityEditor.PackageManager.PackageInfo.FindForAssetPath("Packages/com.vrchat.avatars/package.json");
            var notes=new List<string>{
                "Avatars SDK "+version.version+", "+desc.lipSync+", active renderer "+face.name,
                "Unity vertices "+string.Join(", ",renderers.Select(r=>r.name+"="+r.sharedMesh.vertexCount)),
                "UV sample counts "+string.Join(", ",labels.Select((s,j)=>s+"="+groups[j].Length)),
                "Motion threshold 0.001 mm. UV sample counts include import splits."};
            var rows=new List<string>{"slot,viseme,index,delta_vertices,baked_moved,max_mm,"+
                string.Join(",",labels.Select(s=>s+"_moved,"+s+"_max_mm"))};
            var delta=new Vector3[mesh.vertexCount];
            for (int j=0;j<ids.Length;j++)
            {
                int k=ids[j], frame=mesh.GetBlendShapeFrameCount(k)-1;
                Require(frame>=0 && Mathf.Approximately(mesh.GetBlendShapeFrameWeight(k,frame),100f),"Wrong frame");
                mesh.GetBlendShapeFrameVertices(k,frame,delta,null,null);
                int nonzero=delta.Count(v=>v.sqrMagnitude>0);
                face.SetBlendShapeWeight(k,100);
                var d=Bake().Zip(neutral,Vector3.Distance).ToArray();
                face.SetBlendShapeWeight(k,0);
                int moved=d.Count(x=>x>Epsilon);
                Require(nonzero>0 && moved>0 && d.All(x=>x>=0 && x<float.PositiveInfinity),"Empty or invalid "+names[j]);
                var subset=groups.Select(g=>FormattableString.Invariant(
                    $"{g.Count(i=>d[i]>Epsilon)},{g.Max(i=>d[i])*1000:F6}"));
                rows.Add(FormattableString.Invariant($"{j},{names[j]},{k},{nonzero},{moved},{d.Max()*1000:F6},")+
                    string.Join(",",subset));
            }

            // Hold the Smile expression while changing only speech weights.
            int smile=mesh.GetBlendShapeIndex("EXP_01_Smile");
            Require(smile>=0,"Missing smile");
            face.SetBlendShapeWeight(smile,100);
            var standingSmile=Bake();
            Require(Peak(standingSmile,neutral)>Epsilon,"Missing smile movement");
            Vector3[] Sample(int shape)
            {
                face.SetBlendShapeWeight(shape,100);
                var p=Bake();
                Require(face.GetBlendShapeWeight(smile)==100,"Smile weight lost");
                face.SetBlendShapeWeight(shape,0);
                return p;
            }
            var silence=Sample(ids[0]);
            var speaking=Sample(ids[10]);
            var returned=Sample(ids[0]);
            var smileResidual=Peak(standingSmile,Bake());
            face.SetBlendShapeWeight(smile,0);
            var restResidual=Peak(neutral,Bake());
            var silResidual=Peak(silence,returned);
            Require(Mathf.Max(smileResidual,restResidual,silResidual)<Epsilon,"Return mismatch");
            notes.Add("EXP_01_Smile 100%, sil -> aa -> sil, single viseme at 100%.");
            for(int j=0;j<groups.Length;j++)
            {
                var distances=groups[j].Select(i=>Vector3.Distance(speaking[i],silence[i])).ToArray();
                Require(distances.Max()>Epsilon,"No movement on "+labels[j]);
                notes.Add(FormattableString.Invariant(
                    $"{labels[j]} moved={distances.Count(x=>x>Epsilon)}, max_mm={distances.Max()*1000:F6}"));
            }
            notes.Add(FormattableString.Invariant(
                $"PASS restored_mm sil={silResidual*1000:F6}, smile={smileResidual*1000:F6}, neutral={restResidual*1000:F6}"));
            Directory.CreateDirectory(Output);
            File.WriteAllText(Output+"visemes.csv",string.Join("\n",rows)+"\n");
            File.WriteAllText(Output+"visemes.txt",string.Join("\n",notes)+"\n");
            Debug.Log("[Aona] PASS all 15 visemes on Face with smile and return");
        }
        finally
        {
            Object.DestroyImmediate(baked);
            Object.DestroyImmediate(go);
        }
    }
}
#endif
