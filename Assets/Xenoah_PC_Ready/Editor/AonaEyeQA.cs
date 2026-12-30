#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
using Obj=UnityEngine.Object;
using V=UnityEngine.Vector3;

// Standalone GPU batch, after AonaReferenceQA.Verify. Only the in-memory copy is posed.
public static class AonaEyeQA
{
    const string Output="Proof/eyes/";
    const int N=192;
    const float Pitch=.0005f; // 96 mm square per eye, orthographic front samples
    const byte Other=0, White=1, Lens=2, Pupil=3;
    static void Need(bool b,string message) {if (!b) throw new InvalidDataException(message);}
    static string F(float x) => x.ToString("0.0000",CultureInfo.InvariantCulture);

    static byte[] Regions(SkinnedMeshRenderer face)
    {
        string path=AssetDatabase.GetAssetPath(face.sharedMaterial.GetTexture("_MainTex"));
        var tx=new Texture2D(2,2,TextureFormat.RGBA32,false,true);
        try
        {
            Need(tx.LoadImage(File.ReadAllBytes(path)),"Cannot load eye atlas");
            var rgb=tx.GetPixels32();
            return face.sharedMesh.uv.Select(uv=>{
                int x=Mathf.Clamp(Mathf.FloorToInt(uv.x*tx.width),0,tx.width-1);
                int y=Mathf.Clamp(Mathf.FloorToInt(uv.y*tx.height),0,tx.height-1);
                var p=rgb[x+y*tx.width];
                switch((p.r<<16)|(p.g<<8)|p.b)
                {
                    case 0xFFFEFA: case 0xDBDFE4: return White;
                    case 0x08192B: case 0x133354: return Pupil;
                    case 0x071725: case 0x0C2B4B: case 0x0E3B61: case 0x104E78:
                    case 0x075B91: case 0x006CB2: case 0x007DBF: case 0x008FD1:
                    case 0x19A8DC: case 0x38BCE5: case 0xFFFFFF: case 0x7DDBED:
                    case 0x102638: return Lens;
                    default:return Other;
                }
            }).ToArray();
        }
        finally {Obj.DestroyImmediate(tx);}
    }

    // Rasterize unculled Face triangles, including its lid, lashes and facial skin.
    // No hair or expanded shader outlines. Front=+Z in avatar-local metres.
    sealed class Probe
    {
        readonly float[] cover=new float[N*N], white=new float[N*N],
                         front=new float[N*N], rear=new float[N*N];
        readonly int[] tri;
        readonly byte[] region;
        public int Visible,VisibleWhite,Unsupported,Submerged,Overlap,Intersect;
        public float Near,Far,FrontMin,FrontMax;
        public Probe(Mesh mesh,byte[] regions) {tri=mesh.triangles;region=regions;}
        public void Measure(V[] p,V center)
        {
            Array.Clear(cover,0,cover.Length);Array.Clear(white,0,white.Length);
            Array.Clear(front,0,front.Length);
            for(int i=0;i<rear.Length;i++) rear[i]=1;
            Visible=VisibleWhite=Unsupported=Submerged=Overlap=Intersect=0;
            Near=FrontMin=10000;Far=FrontMax=-10000;
            V origin=center-new V((N-1)*Pitch*.5f,(N-1)*Pitch*.5f,0);
            for(int t=0;t<tri.Length;t+=3)
            {
                int a=tri[t],b=tri[t+1],c=tri[t+2];
                V u=p[a]-origin,v=p[b]-origin,w=p[c]-origin;
                int x0=Mathf.Max(0,Mathf.CeilToInt(Mathf.Min(u.x,Mathf.Min(v.x,w.x))/Pitch));
                int x1=Mathf.Min(N-1,Mathf.FloorToInt(Mathf.Max(u.x,Mathf.Max(v.x,w.x))/Pitch));
                if(x0>x1) continue;
                int y0=Mathf.Max(0,Mathf.CeilToInt(Mathf.Min(u.y,Mathf.Min(v.y,w.y))/Pitch));
                int y1=Mathf.Min(N-1,Mathf.FloorToInt(Mathf.Max(u.y,Mathf.Max(v.y,w.y))/Pitch));
                if(y0>y1) continue;
                v-=u;w-=u;
                float area=v.x*w.y-v.y*w.x;
                if(Mathf.Abs(area)<1e-12f)continue;
                for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++)
                {
                    float dx=x*Pitch-u.x,dy=y*Pitch-u.y;
                    float s=(dx*w.y-dy*w.x)/area,r=(dy*v.x-dx*v.y)/area;
                    if(s<-.00001f || r<-.00001f || s+r>1.00001f) continue;
                    float z=u.z+s*v.z+r*w.z;
                    int k=y*N+x;
                    if(region[a]==White)white[k]=Mathf.Max(white[k],z);
                    else if(region[a]>=Lens)
                    {front[k]=Mathf.Max(front[k],z);rear[k]=Mathf.Min(rear[k],z);}
                    else cover[k]=Mathf.Max(cover[k],z);
                }
            }
            for(int i=0;i<front.Length;i++)
            {
                if(white[i]>Mathf.Max(front[i],cover[i]))VisibleWhite++;
                bool visible=front[i]>Mathf.Max(white[i],cover[i]);
                if(visible) Visible++;
                if(front[i]<=0) continue;
                if(white[i]<=0){if(visible)Unsupported++;continue;}
                Overlap++;
                float back=(rear[i]-white[i])*1000,tip=(front[i]-white[i])*1000;
                Near=Mathf.Min(Near,back);Far=Mathf.Max(Far,back);
                FrontMin=Mathf.Min(FrontMin,tip);FrontMax=Mathf.Max(FrontMax,tip);
                if(tip<-.02f)Submerged++;
                if(back<-.02f && tip>.02f)Intersect++;
            }
        }
        public string Depth() => Overlap==0?",,,":string.Join(",",F(Near),F(Far),F(FrontMin),F(FrontMax));
    }

    // Tiny deterministic 3x5 labels. No system fonts, overlays or UI required.
    sealed class Sheet
    {
        const string Alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
        static readonly string[] Font={
            "25755","65656","34443","65556","74647","74644","34553","55755","72227",
            "11152","55655","44447","57755","57775","25552","65644","25573","65655",
            "34216","72222","55557","55552","55775","55255","55222","71247",
            "75557","26227","71247","71217","55711","74617","64757","71111","75757","75713"};
        readonly Texture2D tex;
        readonly int cols,rows,w,h;
        readonly string file;
        const int Bar=36;
        public Sheet(string name,int width,int height,int columns,int lines,List<Texture2D> owned)
        {
            w=width;h=height;cols=columns;rows=lines;file=name;
            tex=new Texture2D(w*cols,(h+Bar)*rows,TextureFormat.RGB24,false);
            owned.Add(tex);
        }
        public void Draw(Camera cam,Transform root,int index,string label,V focus,float yaw,float size)
        {
            int x=index%cols*w,y=(rows-1-index/cols)*(h+Bar);
            cam.transform.position=root.TransformPoint(focus+Quaternion.Euler(0,yaw,0)*V.forward*3);
            cam.transform.LookAt(root.TransformPoint(focus),root.up);
            cam.orthographicSize=size;cam.aspect=(float)w/h;
            var old=RenderTexture.active;
            var rt=RenderTexture.GetTemporary(w,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
            try
            {
                cam.targetTexture=rt;cam.Render();RenderTexture.active=rt;
                tex.ReadPixels(new Rect(0,0,w,h),x,y,false);
            }
            finally
            {
                cam.targetTexture=null;RenderTexture.active=old;RenderTexture.ReleaseTemporary(rt);
            }
            var pixels=Enumerable.Repeat(new Color32(23,42,64,255),w*Bar).ToArray();
            for(int j=0;j<Bar;j++)for(int k=0;k<5;k++)pixels[j*w+k]=new Color32(74,198,224,255);
            int start=18;
            foreach(char c in label.ToUpperInvariant())
            {
                int key=Alphabet.IndexOf(c);
                if(key>=0)for(int i=0;i<5;i++)for(int j=0;j<3;j++)
                    if(((Font[key][i]-'0')&(4>>j))!=0)
                        for(int z=0;z<4;z++)for(int q=0;q<4;q++)
                            pixels[(8+(4-i)*4+z)*w+start+4*j+q]=new Color32(243,248,255,255);
                start+=16;
            }
            tex.SetPixels32(x,y+h,w,Bar,pixels);
        }
        public void Save()
        {
            tex.Apply(false,false);
            File.WriteAllBytes(Output+file+".png",tex.EncodeToPNG());
        }
    }

    public static void Check()
    {
        Need(Application.isBatchMode,"Run in a dedicated GPU batch process");
        Directory.CreateDirectory(Output);
        var scene=EditorSceneManager.OpenScene("Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity");
        var source=scene.GetRootGameObjects().Single(x=>x.GetComponent<VRCAvatarDescriptor>());
        var preview=new PreviewRenderUtility();
        var textures=new List<Texture2D>();
        var buffers=new Dictionary<SkinnedMeshRenderer,Mesh>();
        try
        {
            var go=Obj.Instantiate(source);
            preview.AddSingleGO(go);go.SetActive(true);
            var root=go.transform;
            var desc=go.GetComponent<VRCAvatarDescriptor>();
            var anim=go.GetComponent<Animator>();
            var face=desc.VisemeSkinnedMesh;
            var so=new SerializedObject(desc);
            var eye=so.FindProperty("customEyeLookSettings");
            var bones=new[]{"leftEye","rightEye"}.Select(n=>
                eye.FindPropertyRelative(n).objectReferenceValue as Transform).ToArray();
            var slots=eye.FindPropertyRelative("eyelidsBlendshapes");
            int blink=slots.GetArrayElementAtIndex(0).intValue;
            Need(so.FindProperty("enableEyeLook").boolValue &&
                bones[0]==anim.GetBoneTransform(HumanBodyBones.LeftEye) &&
                bones[1]==anim.GetBoneTransform(HumanBodyBones.RightEye) && bones.All(t=>t!=null),
                "Descriptor and Humanoid eyes differ");
            Need(eye.FindPropertyRelative("eyelidType").intValue==2 &&
                eye.FindPropertyRelative("eyelidsSkinnedMesh").objectReferenceValue==face &&
                blink>=0 && face.sharedMesh.GetBlendShapeName(blink)=="Blink","Check descriptor eyelids");
            var angles=new[]{"Straight","Left","Right","Up","Down","Left Up","Right Up","Left Down","Right Down"};
            var look=angles.Take(5).Select(n=>new[]{"left","right"}.Select(side=>
                eye.FindPropertyRelative("eyesLooking"+n).FindPropertyRelative(side).quaternionValue).ToArray()).ToList();
            // Diagonals stress both full axes. Do not infer runtime interpolation from these samples.
            for(int g=5;g<9;g++)
            {
                int h=g%2==1?1:2,v=g<7?3:4;
                look.Add(new[]{0,1}.Select(i=>look[h][i]*Quaternion.Inverse(look[0][i])*look[v][i]).ToArray());
            }
            var clips=desc.baseAnimationLayers.Single(x=>x.type==VRCAvatarDescriptor.AnimLayerType.FX)
                .animatorController.animationClips.Distinct().Where(c=>c.name.StartsWith("EXP_"))
                .OrderBy(c=>c.name,StringComparer.Ordinal).ToArray();
            Need(clips.Length==12,"Expected twelve expression clips");
            // Sampling a full Humanoid with AnimationClip.SampleAnimation may rebind
            // its skeleton even when only facial weights are authored. Evaluate the
            // actual Face curves independently and leave the neutral rig untouched.
            string facePath=AnimationUtility.CalculateTransformPath(face.transform,root);
            var weights=clips.Select(clip=>{
                var values=new float[face.sharedMesh.blendShapeCount];
                var bindings=AnimationUtility.GetCurveBindings(clip);
                Need(bindings.Length>0,"Missing FX curves: "+clip.name);
                foreach(var binding in bindings)
                {
                    const string prefix="blendShape.";
                    Need(binding.path==facePath && binding.type==typeof(SkinnedMeshRenderer) &&
                        binding.propertyName.StartsWith(prefix+"EXP_",StringComparison.Ordinal),
                        "Unexpected FX binding on "+clip.name);
                    int index=face.sharedMesh.GetBlendShapeIndex(binding.propertyName.Substring(prefix.Length));
                    var curve=AnimationUtility.GetEditorCurve(clip,binding);
                    Need(index>=0 && curve!=null,"Unbound FX curve on "+clip.name);
                    values[index]=curve.Evaluate(clip.length*.5f);
                }
                int active=face.sharedMesh.GetBlendShapeIndex(clip.name);
                Need(active>=0 && values[active]>99,"Unbound FX clip "+clip.name);
                return values;
            }).ToArray();

            var cam=preview.camera;
            cam.orthographic=true;cam.allowHDR=false;cam.allowMSAA=true;
            cam.clearFlags=CameraClearFlags.SolidColor;cam.backgroundColor=new Color(.89f,.93f,.96f);
            cam.nearClipPlane=.1f;cam.farClipPlane=8;
            foreach(var sm in go.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var m=new Mesh();
                buffers.Add(sm,m);
                var obj=new GameObject("Eye inspection "+sm.name);
                preview.AddSingleGO(obj);
                obj.transform.SetPositionAndRotation(sm.transform.position,sm.transform.rotation);
                obj.transform.localScale=sm.transform.lossyScale;
                // Bake before attaching the renderer. Registering an empty mesh
                // first can make static hair and clothes disappear in a preview.
                sm.BakeMesh(m);
                m.RecalculateBounds();
                Need(m.vertexCount>0 && m.bounds.size.sqrMagnitude>0,"Empty preview mesh: "+sm.name);
                obj.AddComponent<MeshFilter>().sharedMesh=m;
                var draw=obj.AddComponent<MeshRenderer>();
                draw.sharedMaterials=sm.sharedMaterials;
                if(sm!=face)draw.localBounds=m.bounds;
                sm.enabled=false;
            }
            V[] Positions()
            {
                face.BakeMesh(buffers[face]);
                var transform=root.worldToLocalMatrix*face.transform.localToWorldMatrix;
                var p=buffers[face].vertices;
                for(int i=0;i<p.Length;i++)p[i]=transform.MultiplyPoint3x4(p[i]);
                return p;
            }
            var basis=Positions();
            var region=Regions(face);
            var probe=new Probe(face.sharedMesh,region);
            var centers=bones.Select(t=>new V(Mathf.Sign(root.InverseTransformPoint(t.position).x)*.056f,1.455f,0)).ToArray();
            Need(centers[0].x*centers[1].x<0,"Eye pivots must straddle the midline");
            int[] Select(int side,byte color)=>Enumerable.Range(0,basis.Length).Where(i=>
                region[i]==color && basis[i].z>.04f && Mathf.Abs(basis[i].x-centers[side].x)<.048f &&
                Mathf.Abs(basis[i].y-centers[side].y)<.048f).ToArray();
            var pupil=new[]{Select(0,Pupil),Select(1,Pupil)};
            var whites=new[]{Select(0,White),Select(1,White)};
            Need(pupil.All(s=>s.Length>4) && whites.All(s=>s.Length>12),"Check atlas and eye crop");
            var views=new Sheet("Aona-Unity-eyes",600,338,4,3,textures);
            var diagonal=new Sheet("Aona-Unity-eye-diagonals",600,338,4,3,textures);
            var detail=new Sheet("Aona-Unity-eye-detail",468,444,4,3,textures);
            var wink=new Sheet("Aona-Unity-winks",540,460,4,2,textures);
            var fx=new Sheet("Aona-Unity-eye-FX",480,480,4,3,textures);
            var notes=new List<string>{
                "Unity "+Application.unityVersion+" LocalTest / Avatar Descriptor. FX Face curves evaluated at midpoint without Humanoid rebind.",
                "Blink / gaze up / gaze down indices = "+string.Join(" / ",Enumerable.Range(0,slots.arraySize)
                    .Select(i=>slots.GetArrayElementAtIndex(i).intValue)),
                "Left and Right refer to the avatar. Positive X is avatar right. Positive Y is upward.",
                "Diagonals = horizontal times inverse straight times vertical. Full-angle stress poses.",
                "Gaze travel = mean of pupil vertex deltas vs neutral. FX and blink poses also include shape deformation.",
                "CPU Face-only front samples at 0.5 mm spacing. Each count represents 0.25 mm2. No hair or shader stroke.",
                "Rear and front Z minus sclera Z in mm across all overlapping samples, including occluded ones.",
                "Unsupported = visible lens outside white projection. Submerged = lens front more than 0.02 mm behind white.",
                "Straddling = white more than 0.02 mm inside both lens surfaces. Closed leak = visible lens + white.",
                "These are sampled projection diagnostics, not exact surface distances or a live eye-tracking test."};
            var csv=new List<string>{"pose,blink_pct,eye,angle_deg,pupil_dx_mm,pupil_dy_mm,pupil_dz_mm,white_peak_mm,"+
                "lens_visible,white_visible,unsupported,submerged,straddling,overlap,rear_min_mm,rear_max_mm,front_min_mm,front_max_mm,closed_leak"};
            var errors=new List<string>();
            int leaks=0,unsupported=0,submerged=0,crossings=0;
            var original=bones.Select(b=>b.localRotation).ToArray();
            var focus=new V(0,1.455f,.119f);
            void Reset()
            {
                for(int j=0;j<face.sharedMesh.blendShapeCount;j++)face.SetBlendShapeWeight(j,0);
                for(int i=0;i<2;i++)bones[i].localRotation=original[i];
            }
            void Pose(int gaze,int lid,int expression=-1)
            {
                Reset();
                string name=expression<0?angles[gaze]:clips[expression].name;
                if(expression>=0)
                {
                    for(int j=0;j<weights[expression].Length;j++)
                        face.SetBlendShapeWeight(j,weights[expression][j]);
                }
                for(int i=0;i<2;i++)bones[i].localRotation=look[gaze][i];
                face.SetBlendShapeWeight(blink,lid);
                var p=Positions();
                for(int i=0;i<2;i++)
                {
                    string side=i==0?"L":"R";
                    probe.Measure(p,centers[i]);
                    float angle=Quaternion.Angle(look[0][i],look[gaze][i]);
                    V move=V.zero;
                    foreach(int k in pupil[i])move+=p[k]-basis[k];
                    move*=1000f/pupil[i].Length;
                    float white=whites[i].Max(k=>V.Distance(basis[k],p[k]))*1000;
                    bool shut=lid==100 || name=="EXP_02_Laugh" || name=="EXP_11_Cry" || name.EndsWith("Wink_"+side);
                    int leak=shut ? probe.Visible+probe.VisibleWhite : 0;
                    if(expression>=0 && lid==0 && !shut &&
                        (probe.Visible==0 || probe.VisibleWhite==0 || probe.Overlap==0))
                        errors.Add("Missing open FX projection: "+name+" "+side);
                    if(probe.Overlap==0)
                        errors.Add("No projected eye surface: "+name+" "+side+" blink "+lid);
                    leaks=Mathf.Max(leaks,leak);
                    unsupported=Mathf.Max(unsupported,probe.Unsupported);
                    submerged=Mathf.Max(submerged,probe.Submerged);
                    crossings=Mathf.Max(crossings,probe.Intersect);
                    if(expression<0 && lid==0)
                    {
                        notes.Add(name+" "+side+" deg="+F(angle)+" dx_mm="+F(move.x)+" dy_mm="+F(move.y)+
                            " white_mm="+F(white)+" rear_mm="+F(probe.Near)+".."+F(probe.Far));
                        float travel=gaze==1?-move.x:gaze==2?move.x:gaze==3?move.y:-move.y;
                        if(gaze>=5)travel=Mathf.Min((gaze%2==1?-1:1)*move.x,(gaze<7?1:-1)*move.y);
                        if(gaze>0 && (travel<.3f || angle<1 || white>.1f))
                            errors.Add("Check pupil travel or sclera motion: "+name+" "+side);
                        if(probe.Visible==0 || probe.VisibleWhite==0 || probe.Overlap==0)
                            errors.Add("Missing eye projection: "+name+" "+side);
                    }
                    csv.Add(string.Join(",",name,lid,side,F(angle),F(move.x),F(move.y),F(move.z),F(white),
                        probe.Visible,probe.VisibleWhite,probe.Unsupported,probe.Submerged,probe.Intersect,
                        probe.Overlap,probe.Depth(),leak));
                }
                if(expression>=0)
                {
                    if(lid==0 && (name=="EXP_03_Wink_R" || name=="EXP_04_Wink_L"))
                    {
                        int row=name.EndsWith("_R")?0:1;
                        for(int col=0;col<4;col++){
                            float yaw=new float[]{-65,-52,52,65}[col];
                            wink.Draw(cam,root,row*4+col,(row==0?"WINK R  ":"WINK L  ")+(yaw<0?"VIEW L ":"VIEW R ")+Mathf.Abs(yaw),
                                new V(.048f*Mathf.Sign(yaw),1.452f,.115f),yaw,.065f);
                        }
                    }
                    if(lid==0)fx.Draw(cam,root,expression,name.Substring(4).Replace('_',' '),
                        new V(0,1.46f,.06f),0,.218f);
                    return;
                }
                if(gaze==0 && lid==0)
                {
                    views.Draw(cam,root,0,"FRONT",focus,0,.068f);
                    views.Draw(cam,root,1,"QUARTER 45",focus,45,.086f);
                    views.Draw(cam,root,2,"PROFILE L",new V(0,1.455f,.068f),-90,.082f);
                    views.Draw(cam,root,3,"PROFILE R",new V(0,1.455f,.068f),90,.082f);
                }
                if(gaze>=5 && lid%50==0)diagonal.Draw(cam,root,4*(lid/50)+gaze-5,name+"  BLINK "+lid,focus,0,.068f);
                if(gaze>0 && gaze<5 && lid==0)views.Draw(cam,root,3+gaze,name,focus,0,.068f);
                if(gaze==0 && lid>0)views.Draw(cam,root,7+lid/25,"BLINK "+lid,focus,0,.068f);
                if(gaze==0 && lid%50==0)
                    for(int col=0;col<4;col++)
                    {
                        int side=col%2;
                        string label=(side==0?"L":"R")+(col<2?" FRONT":" OBLIQUE 65")+"   BLINK "+lid;
                        detail.Draw(cam,root,4*(lid/50)+col,label,centers[side]+V.forward*.119f,
                            col<2?0:65*Mathf.Sign(centers[side].x),.054f);
                    }
            }
            for(int g=0;g<angles.Length;g++)for(int b=0;b<=100;b+=25)Pose(g,b);
            for(int j=0;j<clips.Length;j++)for(int b=0;b<=100;b+=50)Pose(0,b,j);
            Reset();
            float residual=basis.Zip(Positions(),V.Distance).Max()*1000;
            if(residual>.01f)errors.Add("Neutral restoration failed");
            views.Save();detail.Save();fx.Save();diagonal.Save();wink.Save();
            notes.Add("81 poses / 162 eye crops. Max closed leak="+leaks+", unsupported="+unsupported+
                ", submerged="+submerged+", straddling="+crossings+", return_mm="+F(residual));
            notes.AddRange(errors);
            notes.Add(errors.Count==0?"Descriptor and motion checks passed. Review projection diagnostics separately.":"Motion check failed.");
            File.WriteAllText(Output+"unity-eyes.csv",string.Join("\n",csv)+"\n");
            File.WriteAllText(Output+"eyes.txt",string.Join("\n",notes)+"\n");
            Debug.Log("[AonaEyeQA] "+notes[notes.Count-2]);
            Need(errors.Count==0,string.Join("; ",errors));
        }
        finally
        {
            foreach(var t in textures)Obj.DestroyImmediate(t);
            foreach(var m in buffers.Values)Obj.DestroyImmediate(m);
            preview.Cleanup();
        }
    }
}
#endif
