#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
using Obj=UnityEngine.Object;
using V=UnityEngine.Vector3;

// LocalTest, rendered with its original materials. No imported assets or scenes are saved.
// Compare identical angles and bone rotations. This probe does not run the PhysBone solver.
public static class AonaHairQA
{
    const string Dir="Proof/hair102/";
    const int Size=480, Bar=28, Rowsize=Size+Bar, FramesPerLoop=48;
    static readonly V Focus=new V(.021f,1.454f,-.035f);
    static readonly V SwayFocus=new V(.060f,1.463f,-.105f);
    static readonly string[] Angles={"FRONT","QUARTER 40","PROFILE","BACK"};
    static readonly float[] Yaw={0,40,90,180};

    // Use -batchmode -quit with the GPU enabled. Capture the old version first.
    public static void CaptureBefore() => Capture(true,false);
    public static void Check() => Capture(false,false);
    public static void Frames() => Capture(false,true);

    static void Need(bool ok,string error)
    {
        if(!ok)throw new InvalidOperationException(error);
    }

    // Small deterministic labels for batch renders, without a UI font dependency.
    const string Alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
    static readonly string[] Glyph={
        "25755","65656","34443","65556","74647","74644","34553","55755","72227",
        "11152","55655","44447","57755","57775","25552","65644","25573","65655",
        "34216","72222","55557","55552","55775","55255","55222","71247",
        "75557","26227","71247","71217","55711","45617","64757","71111","75757","75713"};

    static void Caption(Texture2D target,int x,string caption,bool before)
    {
        var color=before?new Color32(65,85,109,255):new Color32(17,68,89,255);
        var pixels=Enumerable.Repeat(color,Size*Bar).ToArray();
        int left=14;
        foreach(char c in caption)
        {
            int index=Alphabet.IndexOf(c);
            if(index>=0)for(int r=0;r<5;r++)for(int j=0;j<3;j++)
                if(((Glyph[index][r]-'0')&(4>>j))!=0)
                    for(int h=0;h<3;h++)for(int w=0;w<3;w++)
                        pixels[(7+3*(4-r)+h)*Size+left+j*3+w]=new Color32(240,247,251,255);
            left+=12;
        }
        target.SetPixels32(x,Size,Size,Bar,pixels);
    }
    static string RowFile(string kind,bool before) => Dir+"Aona-Unity-"+kind+(before?"-before.png":"-after.png");

    static void Compare(string kind)
    {
        // Only one decoded row and one output sheet live at once.
        var row=new Texture2D(2,2,TextureFormat.RGB24,false);
        var result=new Texture2D(4*Size,Rowsize*2,TextureFormat.RGB24,false);
        try
        {
            foreach(bool before in new[]{true,false})
            {
                Need(row.LoadImage(File.ReadAllBytes(RowFile(kind,before))) &&
                    row.width==4*Size && row.height==Rowsize,"Incompatible hair reference");
                result.SetPixels32(0,before?Rowsize:0,row.width,row.height,row.GetPixels32());
            }
            File.WriteAllBytes(Dir+"Aona-Unity-"+kind+".png",result.EncodeToPNG());
        }
        finally {Obj.DestroyImmediate(row);Obj.DestroyImmediate(result);}
    }

    static void Capture(bool before,bool loop)
    {
        Need(Application.isBatchMode,"Use in a dedicated Unity GPU batch");
        Directory.CreateDirectory(Dir);
        if(loop)Directory.CreateDirectory(Dir+"frames");
        else foreach(string kind in new[]{"hair","sway"})
            Need(File.Exists(RowFile(kind,true))!=before,before?"Hair baseline already exists":"Run CaptureBefore on the old model first");

        var scene=EditorSceneManager.OpenScene("Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity");
        var source=scene.GetRootGameObjects().Single(o=>o.GetComponent<VRCAvatarDescriptor>());
        var preview=new PreviewRenderUtility();
        var buffers=new List<Mesh>();
        var temp=RenderTexture.GetTemporary(Size,Size,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
        var old=RenderTexture.active;
        try
        {
            var go=Obj.Instantiate(source);
            preview.AddSingleGO(go);
            go.SetActive(true);
            var root=go.transform;
            var nodes=go.GetComponentsInChildren<Transform>(true).ToDictionary(t=>t.name);
            var chain=Enumerable.Range(1,6).Select(i=>nodes["Ponytail"+i]).ToArray();
            var bind=chain.Select(t=>t.localRotation).ToArray();
            var hair=nodes["Hair"].GetComponent<SkinnedMeshRenderer>();
            Need(hair && hair.sharedMesh && hair.sharedMaterials.All(m=>m && m.shader &&
                m.shader.isSupported && !ShaderUtil.ShaderHasError(m.shader)),"Invalid hair material");
            var spring=chain[0].GetComponents<MonoBehaviour>().Single(x=>x && x.GetType().Name=="VRCPhysBone");
            var anchor=new SerializedObject(spring).FindProperty("rootTransform");
            Need(spring.enabled && anchor!=null && anchor.objectReferenceValue==chain[0],"Incorrect PhysBone root");
            var weights=hair.sharedMesh.boneWeights;
            var notes=new List<string>{
                "LocalTest / Unity "+Application.unityVersion+" / Hair shader: "+hair.sharedMaterial.shader.name,
                "Orthographic. 480x480, 4x MSAA. Views 0, 40, 90, 180 degrees. Sway view 143 degrees.",
                "A 2 second periodic six-joint skinning probe at 24 Hz. Not a live PhysBone simulation.",
                "Hair vertices="+hair.sharedMesh.vertexCount+" triangles="+hair.sharedMesh.triangles.Length/3+
                    " materials="+hair.sharedMaterials.Length};
            for(int j=0;j<chain.Length;j++)
            {
                var t=chain[j];
                Need(t.parent==(j==0?nodes["Head"]:chain[j-1]),"Unexpected ponytail parent");
                int k=Array.IndexOf(hair.bones,t);
                Need(k>=0,"Missing hair bone "+t.name);
                int n=weights.Count(b=>(b.boneIndex0==k && b.weight0>.001f)||(b.boneIndex1==k && b.weight1>.001f)||
                    (b.boneIndex2==k && b.weight2>.001f)||(b.boneIndex3==k && b.weight3>.001f));
                notes.Add(t.name+" weighted_vertices="+n);
            }
            var cam=preview.camera;
            cam.orthographic=true;cam.allowHDR=false;cam.allowMSAA=true;
            cam.clearFlags=CameraClearFlags.SolidColor;cam.backgroundColor=new Color(.89f,.93f,.96f);
            cam.nearClipPlane=.1f;cam.farClipPlane=8;cam.aspect=1;
            Mesh posed=null;
            MeshRenderer hairDraw=null;
            foreach(var skin in go.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var m=new Mesh();
                buffers.Add(m);
                skin.BakeMesh(m);
                m.RecalculateBounds();
                var obj=new GameObject("Posed "+skin.name);
                preview.AddSingleGO(obj);
                obj.transform.SetPositionAndRotation(skin.transform.position,skin.transform.rotation);
                obj.transform.localScale=skin.transform.lossyScale;
                obj.AddComponent<MeshFilter>().sharedMesh=m;
                var draw=obj.AddComponent<MeshRenderer>();
                draw.sharedMaterials=skin.sharedMaterials;
                draw.localBounds=m.bounds;
                if(skin==hair){posed=m;hairDraw=draw;}
                skin.enabled=false;
            }
            Need(posed && hairDraw,"Missing hair renderer");
            var rest=posed.vertices;
            var points=new List<V>(rest.Length);
            var tip0=root.InverseTransformPoint(chain[5].position);
            var changes=new List<string>{"frame,phase_deg,tip_bone_dx_mm,tip_bone_dy_mm,tip_bone_dz_mm,max_vertex_mm,moved_over_0.05mm"};
            float maximum=0;
            float Pose(int frame)
            {
                for(int j=0;j<chain.Length;j++)chain[j].localRotation=bind[j];
                if(frame>=0)
                {
                    // Progressively delayed bends, smallest near the tie. Fixed lengths.
                    for(int j=0;j<chain.Length;j++)
                    {
                        float phase=frame*2*Mathf.PI/FramesPerLoop-.255f*j;
                        float roll=(1.8f+.62f*j)*Mathf.Sin(phase);
                        float pitch=(.85f+.21f*j)*Mathf.Cos(phase);
                        chain[j].rotation=root.rotation*Quaternion.Euler(pitch,0,roll)*
                            Quaternion.Inverse(root.rotation)*chain[j].rotation;
                    }
                }
                hair.BakeMesh(posed);
                posed.RecalculateBounds();
                hairDraw.localBounds=posed.bounds;
                posed.GetVertices(points);
                Need(points.Count==rest.Length,"Changed hair topology");
                float peak=0;
                int moved=0;
                var xf=root.worldToLocalMatrix*hair.transform.localToWorldMatrix;
                for(int i=0;i<rest.Length;i++)
                {
                    float mm=xf.MultiplyVector(points[i]-rest[i]).magnitude*1000;
                    if(mm>.05f)moved++;
                    peak=Mathf.Max(peak,mm);
                }
                if(frame>=0)
                {
                    V d=(root.InverseTransformPoint(chain[5].position)-tip0)*1000;
                    changes.Add(FormattableString.Invariant(
                        $"{frame},{frame*360f/FramesPerLoop:F2},{d.x:F4},{d.y:F4},{d.z:F4},{peak:F4},{moved}"));
                    maximum=Mathf.Max(maximum,peak);
                }
                return peak;
            }

            void Render(Texture2D sheet,int col,V center,float angle,float size)
            {
                cam.orthographicSize=size;
                cam.transform.position=root.TransformPoint(center+Quaternion.Euler(0,angle,0)*V.forward*3);
                cam.transform.LookAt(root.TransformPoint(center),root.up);
                cam.targetTexture=temp;
                cam.Render();
                RenderTexture.active=temp;
                sheet.ReadPixels(new Rect(0,0,Size,Size),col*Size,0,false);
                cam.targetTexture=null;RenderTexture.active=old;
            }

            if(loop)
            {
                var frame=new Texture2D(Size,Size,TextureFormat.RGB24,false);
                try
                {
                    for(int n=0;n<FramesPerLoop;n++)
                    {
                        Pose(n);
                        Render(frame,0,SwayFocus,143,.283f);
                        File.WriteAllBytes(Dir+"frames/hair-"+n.ToString("D3")+".png",frame.EncodeToPNG());
                    }
                }
                finally {Obj.DestroyImmediate(frame);}
            }
            else
            {
                var strip=new Texture2D(4*Size,Rowsize,TextureFormat.RGB24,false);
                try
                {
                    string prefix=before?"BEFORE   ":"AFTER   ";
                    for(int col=0;col<4;col++)
                    {
                        Render(strip,col,Focus,Yaw[col],.282f);
                        Caption(strip,col*Size,prefix+Angles[col],before);
                    }
                    File.WriteAllBytes(RowFile("hair",before),strip.EncodeToPNG());
                    for(int col=0;col<4;col++)
                    {
                        int n=col*FramesPerLoop/4;
                        Pose(n);
                        Render(strip,col,SwayFocus,143,.283f);
                        Caption(strip,col*Size,prefix+"SWAY   "+(90*col)+" DEG PHASE",before);
                    }
                    File.WriteAllBytes(RowFile("sway",before),strip.EncodeToPNG());
                }
                finally {Obj.DestroyImmediate(strip);}
            }
            float residual=Pose(-1);
            notes.Add(FormattableString.Invariant($"Peak displacement mm={maximum:F4}, return mm={residual:F5}"));
            string tag=loop?"loop":before?"before":"after";
            File.WriteAllText(Dir+tag+".csv",string.Join("\n",changes)+"\n");
            File.WriteAllText(Dir+tag+".txt",string.Join("\n",notes)+"\n");
            Need(maximum>2 && residual<.01f,"Hair did not move or restore");
            Debug.Log("[AonaHairQA] "+tag+" "+notes.Last());
        }
        finally
        {
            preview.camera.targetTexture=null;
            RenderTexture.active=old;
            RenderTexture.ReleaseTemporary(temp);
            foreach(var m in buffers)Obj.DestroyImmediate(m);
            preview.Cleanup();
        }
        if(!before && !loop)
        {
            Compare("hair");
            Compare("sway");
        }
    }
}
#endif
