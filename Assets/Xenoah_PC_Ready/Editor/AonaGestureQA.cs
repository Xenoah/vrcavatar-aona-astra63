#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using VRC.SDK3.Avatars.Components;
using Obj=UnityEngine.Object;
using V=UnityEngine.Vector3;
using Q=UnityEngine.Quaternion;

// Offline preview. Curves are read from the local SDK, never copied into the project.
// All changes apply to an isolated clone. No preset, FX layer or scene is saved.
public static class AonaGestureQA
{
    const string Output="Proof/gestures/";
    const string Local="Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity";
    const string Proxies="Packages/com.vrchat.avatars/Samples/AV3 Demo Assets/Animation/ProxyAnim/";
    static readonly string[] Hands={"idle","fist","open","point","peace","rock","gun","thumbs_up"};
    static readonly string[] Sides={"Left","Right"};
    static readonly string[] Digits={"Thumb","Index","Middle","Ring","Little"};
    static void Need(bool value,string problem) { if(!value) throw new InvalidDataException(problem); }
    static float Ease(float t) => Mathf.SmoothStep(0,1,Mathf.Clamp01(t));
    static float MaxDistance(V[] a,V[] b) {
        float result=0;
        for(int i=0;i<a.Length;i++) result=Mathf.Max(result,(a[i]-b[i]).sqrMagnitude);
        return Mathf.Sqrt(result)*1000;
    }

    // Only proxy finger muscle channels are evaluated. A Humanoid handler applies
    // the resulting curves to this avatar's own bone limits and rest axes.
    static Dictionary<int,float> ReadHands(string label) {
        var clip=AssetDatabase.LoadAssetAtPath<AnimationClip>(Proxies+"proxy_hands_"+label+".anim");
        Need(clip,"Install the project's pinned Avatars SDK including hand proxies: "+label);
        var result=new Dictionary<int,float>();
        foreach(var binding in AnimationUtility.GetCurveBindings(clip)) {
            string n=binding.propertyName.Replace("Hand.", " ").Replace('.', ' ');
            int i=Array.IndexOf(HumanTrait.MuscleName,n);
            if(i<0 || !Digits.Any(x=>n.Contains(" "+x+" ")))continue;
            result[i]=AnimationUtility.GetEditorCurve(clip,binding).Evaluate(clip.length*.5f);
        }
        Need(result.Count==40,"Expected 40 hand muscles from "+label+", got "+result.Count);
        return result;
    }

    struct Tri {
        public V a,b,c,lo,hi;
        public Tri(V[] v,int[] idx,int k) {
            a=v[idx[k]]; b=v[idx[k+1]]; c=v[idx[k+2]];
            lo=V.Min(a,V.Min(b,c)); hi=V.Max(a,V.Max(b,c));
        }
        bool Edge(V start,V end) {
            V u=b-a,v=c-a,d=end-start,p=V.Cross(d,v),s=start-a;
            float det=V.Dot(u,p);
            if(Mathf.Abs(det)<1e-14f)return false;
            float x=V.Dot(s,p)/det;
            if(x<=0 || x>=1)return false;
            var q=V.Cross(s,u);
            float y=V.Dot(d,q)/det;
            if(y<=0 || x+y>=1)return false;
            float z=V.Dot(v,q)/det;
            return z>1e-5f && z<.99999f;
        }
        public bool Hits(Tri t) {
            if(hi.x<t.lo.x || t.hi.x<lo.x || hi.y<t.lo.y || t.hi.y<lo.y || hi.z<t.lo.z || t.hi.z<lo.z)return false;
            return Edge(t.a,t.b)||Edge(t.b,t.c)||Edge(t.c,t.a)||t.Edge(a,b)||t.Edge(b,c)||t.Edge(c,a);
        }
    }

    sealed class Fingers {
        readonly int[] triangles;
        readonly List<int>[] groups=Enumerable.Range(0,10).Select(_=>new List<int>()).ToArray();
        public Fingers(SkinnedMeshRenderer renderer) {
            var labels=renderer.bones.Select(t=>{
                int side=Array.FindIndex(Sides,k=>t.name.StartsWith(k,StringComparison.Ordinal));
                int digit=Array.FindIndex(Digits,k=>t.name.Contains(k));
                return side<0||digit<0 ? -1 : side*5+digit;
            }).ToArray();
            var mesh=renderer.sharedMesh;
            var assignment=mesh.boneWeights.Select(w=>w.weight0>.34f?labels[w.boneIndex0]:-1).ToArray();
            triangles=mesh.triangles;
            for(int i=0;i<triangles.Length;i+=3) {
                var n=assignment[triangles[i]];
                if(n>=0 && n==assignment[triangles[i+1]] && n==assignment[triangles[i+2]]) groups[n].Add(i);
            }
            Need(groups.All(x=>x.Count>5),"A finger has no usable triangle group");
        }
        public int Count(V[] verts,out string contact) {
            int hits=0;
            var names=new List<string>();
            var tris=groups.Select(g=>g.Select(k=>new Tri(verts,triangles,k)).OrderBy(t=>t.lo.z).ToArray()).ToArray();
            for(int i=0;i<10;i++) for(int j=i+1;j<(i/5+1)*5;j++) {
                int before=hits;
                foreach(var a in tris[i])foreach(var b in tris[j]) {
                    if(b.lo.z>a.hi.z)break;
                    if(a.Hits(b))hits++;
                }
                if(hits>before)names.Add(Sides[i/5]+"."+Digits[i%5]+"-"+Digits[j%5]+"="+(hits-before));
            }
            contact=string.Join(" ",names);
            return hits;
        }
    }

    // Match the inner lip loop through the two adjoining material swatches.
    // FBX can split a vertex at a UV boundary: match the shared bind coordinate.
    sealed class Mouth {
        readonly int top,bottom;
        public Mouth(SkinnedMeshRenderer face,V[] rest) {
            string path=AssetDatabase.GetAssetPath(face.sharedMaterial.GetTexture("_MainTex"));
            Need(!string.IsNullOrEmpty(path) && File.Exists(path),"Missing local face atlas");
            var atlas=new Texture2D(2,2,TextureFormat.RGBA32,false,true);
            try {
                Need(ImageConversion.LoadImage(atlas,File.ReadAllBytes(path)),"Failed to decode face atlas");
                var pixels=atlas.GetPixels32();
                var uv=face.sharedMesh.uv;
                List<int> Swatch(int rgb) {
                    var found=new List<int>();
                    for(int i=0;i<uv.Length;i++){
                        int x=Mathf.Clamp(Mathf.FloorToInt(uv[i].x*atlas.width),0,atlas.width-1);
                        int y=Mathf.Clamp(Mathf.FloorToInt(uv[i].y*atlas.height),0,atlas.height-1);
                        var p=pixels[y*atlas.width+x];
                        if(Math.Abs(p.r-(rgb>>16))<=1 && Math.Abs(p.g-((rgb>>8)&255))<=1 && Math.Abs(p.b-(rgb&255))<=1)found.Add(i);
                    }
                    return found;
                }
                var outer=Swatch(0x461e27);
                var inner=Swatch(0x603137);
                var edge=outer.Where(i=>inner.Any(j=>(rest[i]-rest[j]).sqrMagnitude<1e-12f)).ToArray();
                Need(edge.Length>=20,"Missing 3D lip loop, check the current FBX and texture");
                float middle=edge.Min(i=>Mathf.Abs(rest[i].x));
                var center=edge.Where(i=>Mathf.Abs(rest[i].x)<middle+.0001f).OrderBy(i=>rest[i].y).ToArray();
                Need(center.Length>=2,"Missing central lip vertices");
                bottom=center[0]; top=center[center.Length-1];
                Need(rest[top].y>rest[bottom].y,"No neutral lip separation");
            } finally { Obj.DestroyImmediate(atlas); }
        }
        public float Gap(V[] points) => 1000*(points[top].y-points[bottom].y);
    }

    static void Captions() {
        var header=@"[Script Info]
ScriptType: v4.00+
PlayResX: 1152
PlayResY: 512
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Head,Segoe UI,23,&H00FFFFFF,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,1.0,0,1,0,0,5,0,0,0,1
Style: Note,Meiryo,24,&H00FFFFFF,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: Hint,Meiryo,16,&H00E4CE89,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,0,0,5,0,0,0,1

[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text";
        var labels=new List<string>{header};
        string Stamp(int n) => "0:00:"+(n/24).ToString("D2")+"."+(n%24*100/24).ToString("D2");
        void Add(int start,int end,int x,int y,string text,string style="Note") {
            labels.Add("Dialogue: 0,"+Stamp(start)+","+Stamp(end)+","+style+",,0,0,0,,{\\pos("+x+","+y+")}"+text);
        }
        Add(0,216,190,26,"LEFT HAND","Head");
        Add(0,216,576,26,"AONA    /    UNITY PREVIEW","Head");
        Add(0,216,962,26,"RIGHT HAND","Head");
        Add(0,216,190,456,"ハンドジェスチャー","Hint");
        Add(0,216,576,456,"表情","Hint");
        Add(0,216,962,456,"口形","Hint");
        var gestures=new[]{"ニュートラル","グー","パー","指差し","ピース","ロック","ハンドガン","サムズアップ"};
        var moods=new[]{"笑顔","笑い","ウィンク R","ウィンク L","驚き","心配","考え中","照れ","怒り","悲しみ","涙","得意顔"};
        var speech="sil PP FF TH DD kk CH SS nn RR aa E ih oh ou".Split(' ');
        for(int i=0;i<8;i++)Add(i*24,(i+1)*24,190,485,"0"+i+"    "+gestures[i]);
        Add(0,96,576,485,"ニュートラル");
        for(int i=0;i<12;i++)Add(96+i*8,104+i*8,576,485,moods[i]);
        for(int i=0;i<32;i++)Add(i*6,i*6+6,962,485,speech[i%15]+"   →   "+speech[(i+1)%15]);
        foreach(int x in new[]{190,576,962}) {
            Add(192,203,x,485,"一時停止");
            Add(203,216,x,485,"中立へ");
        }
        File.WriteAllLines(Output+"labels.ass",labels,new System.Text.UTF8Encoding(false));
    }

    sealed class Render : IDisposable {
        readonly List<GameObject> copies=new List<GameObject>();
        readonly Dictionary<SkinnedMeshRenderer,Mesh> buffers=new Dictionary<SkinnedMeshRenderer,Mesh>();
        readonly Camera cam;
        readonly Transform root;
        public Render(GameObject avatar,PreviewRenderUtility preview) {
            root=avatar.transform; cam=preview.camera;
            cam.clearFlags=CameraClearFlags.SolidColor;
            cam.backgroundColor=new Color(.888f,.928f,.96f);
            cam.orthographic=true;cam.nearClipPlane=.1f;cam.farClipPlane=8;
            foreach(var sm in avatar.GetComponentsInChildren<SkinnedMeshRenderer>()) {
                var m=new Mesh();
                var go=new GameObject("Posed "+sm.name);
                preview.AddSingleGO(go);
                go.AddComponent<MeshFilter>().sharedMesh=m;
                go.AddComponent<MeshRenderer>().sharedMaterials=sm.sharedMaterials;
                buffers.Add(sm,m);copies.Add(go);
                sm.enabled=false;
            }
        }
        public void Bake() {
            int i=0;
            foreach(var pair in buffers) {
                var t=pair.Key.transform;
                var c=copies[i++].transform;
                c.SetPositionAndRotation(t.position,t.rotation);
                c.localScale=t.lossyScale;
                pair.Key.BakeMesh(pair.Value);
            }
        }
        public V[] Points(SkinnedMeshRenderer renderer) {
            var xf=root.worldToLocalMatrix*renderer.localToWorldMatrix;
            var data=buffers[renderer].vertices;
            for(int i=0;i<data.Length;i++)data[i]=xf.MultiplyPoint3x4(data[i]);
            return data;
        }
        public void Draw(Texture2D sheet,int x,int y,int w,int h,V center,V direction,V up,float radius) {
            cam.transform.position=root.TransformPoint(center+direction.normalized*3);
            cam.transform.LookAt(root.TransformPoint(center),root.TransformDirection(up));
            cam.orthographicSize=radius;cam.aspect=(float)w/h;
            var old=RenderTexture.active;
            var rt=RenderTexture.GetTemporary(w,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
            try {
                cam.targetTexture=rt;cam.Render();
                RenderTexture.active=rt;
                sheet.ReadPixels(new Rect(0,0,w,h),x,y,false);
            } finally {
                cam.targetTexture=null;RenderTexture.active=old;RenderTexture.ReleaseTemporary(rt);
            }
        }
        public void Dispose() {
            foreach(var go in copies)Obj.DestroyImmediate(go);
            foreach(var m in buffers.Values)Obj.DestroyImmediate(m);
        }
    }

    public static void Batch() {
        Need(Application.isBatchMode,"Use in a batch process");
        EditorSceneManager.OpenScene(Local);
        Check();
    }

    [MenuItem("Tools/Aona Motion QA/Check gestures and speech (local)")]
    public static void Check() {
        Directory.CreateDirectory(Output+"frames");
        var scene=SceneManager.GetActiveScene();
        Need(scene.path==Local,"Open "+Local);
        var source=scene.GetRootGameObjects().Single(x=>x.GetComponent<VRCAvatarDescriptor>());
        var preview=new PreviewRenderUtility();
        var textures=new List<Texture2D>();
        Texture2D Canvas(int w,int h) {
            var tex=new Texture2D(w,h,TextureFormat.RGB24,false);
            textures.Add(tex);return tex;
        }
        try {
            var go=Obj.Instantiate(source);
            preview.AddSingleGO(go);go.SetActive(true);
            var anim=go.GetComponent<Animator>();
            Need(anim && anim.avatar.isValid && anim.avatar.isHuman,"Invalid humanoid");
            var desc=go.GetComponent<VRCAvatarDescriptor>();
            var face=desc.VisemeSkinnedMesh;
            var body=go.GetComponentsInChildren<SkinnedMeshRenderer>().Single(x=>x.name=="Body");
            var transform=go.transform;
            var nodes=go.GetComponentsInChildren<Transform>(true);
            var positions=nodes.Select(t=>t.localPosition).ToArray();
            var rotations=nodes.Select(t=>t.localRotation).ToArray();
            var scales=nodes.Select(t=>t.localScale).ToArray();
            void Reset(bool keepHands=false) {
                for(int i=0;i<nodes.Length;i++) {
                    if(keepHands && Digits.Any(n=>nodes[i].name.Contains(n)))continue;
                    nodes[i].SetLocalPositionAndRotation(positions[i],rotations[i]);
                    nodes[i].localScale=scales[i];
                }
                for(int i=0;i<face.sharedMesh.blendShapeCount;i++)face.SetBlendShapeWeight(i,0);
            }
            var gestures=Hands.Select(ReadHands).ToArray();
            var expressions=desc.baseAnimationLayers.Single(x=>x.type==VRCAvatarDescriptor.AnimLayerType.FX)
                .animatorController.animationClips.Distinct().Where(x=>x.name.StartsWith("EXP_")).OrderBy(x=>x.name).ToArray();
            Need(expressions.Length==12,"Expected all expression clips");
            var fx=expressions.Select(c=>{
                Reset();c.SampleAnimation(go,c.length*.5f);
                int ix=face.sharedMesh.GetBlendShapeIndex(c.name);
                Need(ix>=0 && face.GetBlendShapeWeight(ix)>99,"FX clip not bound: "+c.name);
                return ix;
            }).ToArray();
            var lips=desc.VisemeBlendShapes.Select(face.sharedMesh.GetBlendShapeIndex).ToArray();
            int blink=face.sharedMesh.GetBlendShapeIndex("Blink");
            Need(lips.Length==15 && lips.All(i=>i>=0) && blink>=0,"Incomplete speech");
            Reset();
            var eyes=Sides.Select(s=>nodes.Single(t=>t.name==s+"Eye")).ToArray();
            var wrists=Sides.Select(s=>nodes.Single(t=>t.name==s+"Hand")).ToArray();
            var gaze=eyes.Select(t=>t.localRotation).ToArray();
            var handSheet=Canvas(4*400,4*400);
            var lipSheet=Canvas(5*336,3*224);
            var faceSheet=Canvas(4*416,3*416);
            var frame=Canvas(1152,384);
            var report=new List<string>();
            var lines=new List<string>{"frame,hand,viseme,expression,blink,gaze_deg,hand_peak_mm,face_peak_mm,lip_gap_mm,interdigit_pairs,contact_detail"};
            var fingers=new Fingers(body);
            var handler=new HumanPoseHandler(anim.avatar,transform);
            try {
                HumanPose initial=new HumanPose();
                handler.GetHumanPose(ref initial);
                var pose=initial;pose.muscles=(float[])initial.muscles.Clone();
                using(var view=new Render(go,preview)) {
                    Reset();view.Bake();
                    var originalBody=view.Points(body);
                    var originalFace=view.Points(face);
                    var mouth=new Mouth(face,originalFace);
                    var eye=desc.ViewPosition;
                    void Palm(Texture2D dest,int side,int x,int y,int size) {
                        float s=side==0?-1:1;
                        V up=new V(s,0,0);
                        V focus=transform.InverseTransformPoint(wrists[side].position)+up*.057f;
                        view.Draw(dest,x,y,size,size,focus,new V(s*.28f,-1,.48f),up,.121f);
                    }
                    int contacts=0,peak=0;
                    float pp=0,aa=0;
                    float firstHeight=0,minHeight=1000,maxHeight=0;
                    V[] frozenBody=null,frozenFace=null;
                    float maxDrift=0;
                    // 24 Hz. First pass speaks each phoneme. Second pass layers all
                    // 12 FX expressions with speech, blinks and gaze. Hold, then release.
                    for(int f=0;f<216;f++) {
                        int t=Math.Min(f,191);
                        float release=1-Ease((f-202)/11f);
                        int gesture=t/24;
                        float hg=Ease((t%24)/12f);
                        Reset();
                        foreach(int idx in gestures[0].Keys) {
                            float a=gestures[Math.Max(0,gesture-1)][idx];
                            float b=gestures[gesture][idx];
                            pose.muscles[idx]=Mathf.Lerp(initial.muscles[idx],Mathf.Lerp(a,b,hg),release);
                        }
                        handler.SetHumanPose(ref pose);
                        Reset(true);
                        if(release<=0)Reset();
                        int v=(t/6)%15,next=(v+1)%15;
                        float cross=Ease((t%6)/5f);
                        face.SetBlendShapeWeight(lips[v],100*(1-cross)*release);
                        face.SetBlendShapeWeight(lips[next],100*cross*release);
                        int mood=t<96?-1:(t-96)/8;
                        float lid=0,look=0;
                        if(mood>=0) {
                            float a=Ease((t%8)/4f);
                            if(mood>0)face.SetBlendShapeWeight(fx[mood-1],100*(1-a)*release);
                            face.SetBlendShapeWeight(fx[mood],100*a*release);
                            lid=100*Ease(1-Mathf.Abs(t%24-10)/3f)*release;
                            look=10*Mathf.Sin((t-96)*.109f)*release;
                            face.SetBlendShapeWeight(blink,lid);
                            for(int i=0;i<2;i++)eyes[i].localRotation=gaze[i]*Q.Euler(0,look,0);
                        }
                        view.Bake();
                        var bv=view.Points(body);var fv=view.Points(face);
                        float db=MaxDistance(bv,originalBody),df=MaxDistance(fv,originalFace);
                        Need(!float.IsNaN(db+df),"Nonfinite geometry");
                        if(f==191) { frozenBody=bv;frozenFace=fv; }
                        if(f>=192 && f<=202)maxDrift=Mathf.Max(maxDrift,MaxDistance(bv,frozenBody),MaxDistance(fv,frozenFace));
                        if(f==215) {
                            Need(db<.01f && df<.01f && maxDrift<.01f,"Neutral/hold drift");
                            report.Add(FormattableString.Invariant($"neutral_body_mm={db:F6} neutral_face_mm={df:F6} pause_max_mm={maxDrift:F6}"));
                        }
                        int count=fingers.Count(bv,out string detail);
                        if(count>0)contacts++;
                        peak=Math.Max(peak,count);
                        float height=mouth.Gap(fv);
                        if(f==6)pp=height;
                        if(f==60)aa=height;
                        if(f==0)firstHeight=height;
                        minHeight=Math.Min(minHeight,height);maxHeight=Math.Max(maxHeight,height);
                        string moodName=mood<0?"none":expressions[mood].name;
                        string phoneme=desc.VisemeBlendShapes[v];
                        lines.Add(FormattableString.Invariant($"{f},{Hands[gesture]},{phoneme},{moodName},{lid:F2},{look:F2},{db:F5},{df:F5},{height:F5},{count},{detail}"));
                        if(f<192 && f%24==16)for(int j=0;j<2;j++)Palm(handSheet,j,400*(gesture%4),400*(3-gesture/4*2-j),400);
                        if(f<90 && f%6==0) {
                            V lipCenter=eye+new V(0,-.087f,.024f);
                            view.Draw(lipSheet,336*(v%5),224*(2-v/5),336,224,lipCenter,V.forward,V.up,.046f);
                        }
                        if(f>=96 && f<192 && f%8==5)
                            view.Draw(faceSheet,416*(mood%4),416*(2-mood/4),416,416,eye+new V(.032f,.021f,0),V.forward,V.up,.239f);
                        Palm(frame,0,0,0,384);
                        view.Draw(frame,384,0,384,384,eye+new V(.032f,.021f,0),V.forward,V.up,.239f);
                        Palm(frame,1,768,0,384);
                        frame.Apply(false,false);
                        File.WriteAllBytes(Output+"frames/pose_"+f.ToString("D4")+".jpg",frame.EncodeToJPG(94));
                    }
                    report.Add("24 Hz, 216 sampled frames, both hands, 8 SDK proxy clips, 40 Humanoid channels, 15 visemes, 12 FX clips.");
                    report.Add("hand order "+string.Join(" ",Hands)+"; rows L/R for 0-3, L/R for 4-7.");
                    report.Add("lip order "+string.Join(" ",desc.VisemeBlendShapes));
                    report.Add("expression order "+string.Join(" ",expressions.Select(c=>c.name)));
                    report.Add($"frames_with_interdigit_hits={contacts} peak_pairs={peak}");
                    report.Add(FormattableString.Invariant($"gap_sil_mm={firstHeight:F4} PP_mm={pp:F4} aa_mm={aa:F4} min_mm={minHeight:F4} max_mm={maxHeight:F4}"));
                    report.Add("Interdigit = strict edge-triangle intersections between different dominant-weight fingers; palm webs and coplanar contacts excluded.");
                    report.Add("Aperture = signed vertical separation between center points of the inner lip loop in avatar space.");
                    Need(firstHeight<2 && pp<2 && aa>15 && minHeight>0 && maxHeight<120,"Unexpected central lip gap");
                }
            } finally { handler.Dispose(); }
            foreach(var t in textures)t.Apply(false,false);
            File.WriteAllBytes(Output+"Hands.png",handSheet.EncodeToPNG());
            File.WriteAllBytes(Output+"Speech.png",lipSheet.EncodeToPNG());
            File.WriteAllBytes(Output+"Expressions.png",faceSheet.EncodeToPNG());
            File.WriteAllLines(Output+"motion.csv",lines);
            File.WriteAllLines(Output+"result.txt",report);
            Captions();
            Debug.Log("AonaGestureQA completed\n"+string.Join("\n",report));
        } finally {
            foreach(var t in textures)Obj.DestroyImmediate(t);
            preview.Cleanup();
        }
    }
}
#endif
