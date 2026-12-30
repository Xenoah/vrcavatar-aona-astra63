#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
namespace AonaMotionQA {
public static class Check {
const string Dir="Assets/Xenoah_PC_Ready/Run/";
static readonly string Out=Path.GetFullPath("Logs/Aona-Motion-QA-v2");
static readonly List<string> lines=new List<string>();
static void Log(string v){lines.Add(v); Debug.Log("[AonaQA] "+v);}
static void Need(bool p,string m){if(!p)throw new Exception(m);}
static bool Fin(Vector3 p)=>!(float.IsNaN(p.x+p.y+p.z)||float.IsInfinity(p.x+p.y+p.z));
static float Diff(Vector3[] a,Vector3[] b,out int n){Need(a.Length==b.Length,"vertex count changed");n=0;float max=0;for(int i=0;i<a.Length;i++){Need(Fin(b[i]),"nonfinite vertex");float d=Vector3.Distance(a[i],b[i]); if(d>.00005f)n++;max=Mathf.Max(max,d);}return max;}
static Vector3[] MeshPts(IEnumerable<SkinnedMeshRenderer> rs){var vs=new List<Vector3>();var m=new Mesh();try{foreach(var r in rs){r.BakeMesh(m);vs.AddRange(m.vertices.Select(p=>r.transform.TransformPoint(p)));}return vs.ToArray();}finally{UnityEngine.Object.DestroyImmediate(m);}}
static SkinnedMeshRenderer[] shotMeshes;
static void Shot(PreviewRenderUtility u,string f,Vector3 at,Vector3 direction,float scale){
var cam=u.camera;cam.orthographic=true;cam.orthographicSize=scale;cam.nearClipPlane=.01f;cam.farClipPlane=30f;cam.clearFlags=CameraClearFlags.SolidColor;cam.backgroundColor=new Color(.20f,.25f,.34f);cam.transform.position=at+direction.normalized*3;cam.transform.LookAt(at,Vector3.up);
var temp=new List<GameObject>();var baked=new List<Mesh>();try{
foreach(var sm in shotMeshes){var mesh=new Mesh();sm.BakeMesh(mesh);baked.Add(mesh);var go=new GameObject("Baked proof mesh");u.AddSingleGO(go);temp.Add(go);go.transform.SetPositionAndRotation(sm.transform.position,sm.transform.rotation);go.transform.localScale=sm.transform.lossyScale;go.AddComponent<MeshFilter>().sharedMesh=mesh;go.AddComponent<MeshRenderer>().sharedMaterials=sm.sharedMaterials;sm.enabled=false;}
var rect=new Rect(0,0,560,560);u.BeginStaticPreview(rect);cam.clearFlags=CameraClearFlags.SolidColor;cam.backgroundColor=new Color(.20f,.25f,.34f);cam.Render();var t=u.EndStaticPreview();File.WriteAllBytes(Path.Combine(Out,f+".png"),t.EncodeToPNG());UnityEngine.Object.DestroyImmediate(t);
}finally{foreach(var sm in shotMeshes)sm.enabled=true;foreach(var go in temp)UnityEngine.Object.DestroyImmediate(go);foreach(var mesh in baked)UnityEngine.Object.DestroyImmediate(mesh);}
}
[MenuItem("Tools/Aona Motion QA/Run pose and facial checks (local)")]
public static void Run(){
Directory.CreateDirectory(Out);lines.Clear();
var u=new PreviewRenderUtility();try{
var asset=AssetDatabase.LoadAssetAtPath<GameObject>(Dir+"Xenoah.prefab");Need(asset!=null,"No target prefab");
var g=UnityEngine.Object.Instantiate(asset);u.AddSingleGO(g);var anim=g.GetComponent<Animator>();var d=g.GetComponent<VRCAvatarDescriptor>();Need(anim.avatar.isValid&&anim.avatar.isHuman,"Invalid humanoid");
var rs=g.GetComponentsInChildren<SkinnedMeshRenderer>();shotMeshes=rs;var f=d.VisemeSkinnedMesh;var bones=g.GetComponentsInChildren<Transform>();
var localPos=bones.Select(x=>x.localPosition).ToArray();var localRot=bones.Select(x=>x.localRotation).ToArray();
Action reset=()=>{for(int i=0;i<bones.Length;i++){bones[i].localPosition=localPos[i];bones[i].localRotation=localRot[i];}for(int i=0;i<f.sharedMesh.blendShapeCount;i++)f.SetBlendShapeWeight(i,0);};
u.lights[0].intensity=1.35f;u.lights[0].transform.rotation=Quaternion.Euler(16,153,0);u.lights[1].intensity=.68f;u.lights[1].transform.rotation=Quaternion.Euler(12,-150,0);u.ambientColor=new Color(.69f,.70f,.76f);
Log("Unity "+Application.unityVersion+" | mesh "+string.Join(", ",rs.Select(r=>r.name))+" | basis "+g.transform.forward);
var faceBase=MeshPts(new[]{f});var allBase=MeshPts(rs);var fp=new Vector3(0,d.ViewPosition.y-.018f,.065f);var front=new Vector3(0,.02f,1);Shot(u,"01-neutral",fp,front,.16f);
var so=new SerializedObject(d);var eyes=so.FindProperty("customEyeLookSettings");var l=eyes.FindPropertyRelative("leftEye").objectReferenceValue as Transform;var r=eyes.FindPropertyRelative("rightEye").objectReferenceValue as Transform;Need(l&&r&&so.FindProperty("enableEyeLook").boolValue,"eye settings missing");
var l0=l.localRotation;var r0=r.localRotation;
foreach(var name in new[]{"Left","Right","Up","Down"}){
 reset();var e=eyes.FindPropertyRelative("eyesLooking"+name);l.localRotation=e.FindPropertyRelative("left").quaternionValue;r.localRotation=e.FindPropertyRelative("right").quaternionValue;
 float dl=Quaternion.Angle(l0,l.localRotation),dr=Quaternion.Angle(r0,r.localRotation);int n;float delta=Diff(allBase,MeshPts(rs),out n);Log("EYE "+name+" L="+dl.ToString("F2")+" R="+dr.ToString("F2")+" moved="+n+" max_mm="+(delta*1000).ToString("F2"));Need(dl>6&&dr>6&&delta>.0003f&&n>10,"Eye bones do not deform mesh: "+name);if(name=="Left")Shot(u,"02-gaze-left",fp,front,.16f);if(name=="Right")Shot(u,"03-gaze-right",fp,front,.16f);
}
reset();int blink=eyes.FindPropertyRelative("eyelidsBlendshapes").GetArrayElementAtIndex(0).intValue;Need(blink>=0&&f.sharedMesh.GetBlendShapeName(blink).EndsWith("Blink"),"bad eyelid key");
f.SetBlendShapeWeight(blink,100);int bn;float bd=Diff(faceBase,MeshPts(new[]{f}),out bn);Need(bn>8&&bd>.001f,"Blink mesh does not move");Log("BLINK "+bn+" vertices; "+(bd*1000).ToString("F2")+" mm");Shot(u,"04-blink",fp,front,.16f);
foreach(var key in d.VisemeBlendShapes){
 reset();int i=f.sharedMesh.GetBlendShapeIndex(key);Need(i>=0,"missing "+key);f.SetBlendShapeWeight(i,100);int n;float x=Diff(faceBase,MeshPts(new[]{f}),out n);Log("MOUTH "+key+" moved="+n+" max_mm="+(x*1000).ToString("F2"));
 if(!key.EndsWith("_sil"))Need(n>5&&x>.00035f,"viseme did not move "+key);
 if(key.EndsWith("_aa"))Shot(u,"05-aa",fp,front,.16f);if(key.EndsWith("_ou"))Shot(u,"06-ou",fp,front,.16f);
}
reset();f.SetBlendShapeWeight(blink,100);f.SetBlendShapeWeight(f.sharedMesh.GetBlendShapeIndex(d.VisemeBlendShapes.First(k=>k.EndsWith("_aa"))),100);int cb;Diff(faceBase,MeshPts(new[]{f}),out cb);Shot(u,"07-blink-and-aa",fp,front,.16f);Log("BLINK_AND_MOUTH moved="+cb);
reset();var fx=d.baseAnimationLayers.First(x=>x.type==VRCAvatarDescriptor.AnimLayerType.FX).animatorController;foreach(var c in fx.animationClips.Where(x=>x.name.StartsWith("EXP_")).OrderBy(x=>x.name)){
reset();c.SampleAnimation(g,c.length*.5f);int ix=f.sharedMesh.GetBlendShapeIndex(c.name);Need(ix>=0&&f.GetBlendShapeWeight(ix)>99,"FX clip does not set its target "+c.name);var w=f.GetBlendShapeWeight(ix);reset();f.SetBlendShapeWeight(ix,w);int n;float x=Diff(faceBase,MeshPts(new[]{f}),out n);Log("EXP "+c.name+" moved="+n);Need(n>4&&x>.0003,"expression clip does not move "+c.name);if(c.name.StartsWith("EXP_01"))Shot(u,"08-smile",fp,front,.16f);
}
reset();var handler=new HumanPoseHandler(anim.avatar,g.transform);try{
HumanPose orig=new HumanPose();handler.GetHumanPose(ref orig);var muscle=HumanTrait.MuscleName;
Func<string,int> id=(string n)=>Array.FindIndex(muscle,x=>x.Equals(n,StringComparison.OrdinalIgnoreCase));
Action<Dictionary<string,float>> pose=values=>{reset();var h=orig;h.muscles=(float[])orig.muscles.Clone();foreach(var pair in values){int i=id(pair.Key);Need(i>=0,"no muscle "+pair.Key);h.muscles[i]=pair.Value;}handler.SetHumanPose(ref h);};
pose(new Dictionary<string,float>());var poseBase=MeshPts(rs);var poseRot=bones.Select(x=>x.localRotation).ToArray();var bs=new[]{HumanBodyBones.Spine,HumanBodyBones.Head,HumanBodyBones.LeftLowerArm,HumanBodyBones.RightLowerArm,HumanBodyBones.LeftLowerLeg,HumanBodyBones.RightLowerLeg};
pose(new Dictionary<string,float>{{"Spine Twist Left-Right",.42f},{"Head Turn Left-Right",-.35f},{"Left Forearm Stretch",-.50f},{"Right Forearm Stretch",-.42f},{"Left Lower Leg Stretch",-.52f},{"Right Lower Leg Stretch",-.45f},{"Left Upper Leg Front-Back",.37f},{"Right Upper Leg Front-Back",-.30f}});
foreach(var hb in bs){var t=anim.GetBoneTransform(hb);float v=Quaternion.Angle(poseRot[Array.IndexOf(bones,t)],t.localRotation);Log("BODY "+hb+" deg="+v.ToString("F2"));Need(v>3,"body joint stationary: "+hb);}
int bodyN;var bodyD=Diff(poseBase,MeshPts(rs),out bodyN);Need(bodyN>300&&bodyD>.05f,"full-body skin did not move");Log("BODY skin vertices="+bodyN+" max_m="+bodyD.ToString("F3"));Shot(u,"09-body-pose",new Vector3(0,.80f,.02f),new Vector3(.35f,.18f,1),1.03f);
foreach(var side in new[]{"Left","Right"}){
 foreach(var digit in new[]{"Thumb","Index","Middle","Ring","Little"}){
 var vv=new Dictionary<string,float>();for(int j=1;j<=3;j++)vv[side+" "+digit+" "+j+" Stretched"]=-.65f;pose(vv);
 for(int j=0;j<3;j++){var hb=(HumanBodyBones)Enum.Parse(typeof(HumanBodyBones),side+digit+new[]{"Proximal","Intermediate","Distal"}[j]);var t=anim.GetBoneTransform(hb);Need(t,"missing "+hb);float v=Quaternion.Angle(poseRot[Array.IndexOf(bones,t)],t.localRotation);Log("FINGER "+hb+" deg="+v.ToString("F2"));Need(v>3,"finger joint stationary: "+hb);}
 int n;float md=Diff(poseBase,MeshPts(rs),out n);Log("FINGER_SKIN "+side+" "+digit+" vertices="+n+" max_mm="+(md*1000).ToString("F2"));Need(n>5&&md>.002f,"finger mesh not deforming "+side+" "+digit);
 }
 var v2=new Dictionary<string,float>();foreach(var digit in new[]{"Index","Middle","Ring","Little"})for(int j=1;j<=3;j++)v2[side+" "+digit+" "+j+" Stretched"]=-.66f;for(int j=1;j<=3;j++)v2[side+" Thumb "+j+" Stretched"]=-.3f;
 var hand=anim.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones),side+"Hand"));
 var index=anim.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones),side+"IndexProximal"));var little=anim.GetBoneTransform((HumanBodyBones)Enum.Parse(typeof(HumanBodyBones),side+"LittleProximal"));
 pose(new Dictionary<string,float>());var center=(index.position+little.position)*.5f;var normal=Vector3.Cross(index.position-hand.position,little.position-hand.position).normalized; if(normal.y<0)normal=-normal;var angle=(normal+front*.55f).normalized;
 Shot(u,"10-"+side+"-open",center,angle,.13f);
 pose(v2);center=(index.position+little.position)*.5f;Shot(u,"11-"+side+"-flex",center,angle,.13f);
}
}finally{handler.Dispose();}
reset();int end;Need(Diff(allBase,MeshPts(rs),out end)<.00025f,"neutral not restored");Log("PASS neutral restored; eye, lip, expression, torso/limbs and 30 finger joints.");
}catch(Exception e){Log("FAIL "+e); }finally{u.Cleanup();File.WriteAllLines(Path.Combine(Out,"result.txt"),lines,new UTF8Encoding(false));AssetDatabase.Refresh();} }
}
}
#endif