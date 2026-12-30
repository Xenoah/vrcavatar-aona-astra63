#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Text;
using System.Reflection;
using System.Threading.Tasks;
using UnityEngine;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine.SceneManagement;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3.Avatars.ScriptableObjects;
using VRC.SDKBase;
using Menu = VRC.SDK3.Avatars.ScriptableObjects.VRCExpressionsMenu;

namespace Xenoah.AonaPC {
public static class Preflight {
    const string Dir="Assets/Xenoah_PC_Ready";
    const string Source=Dir+"/Xenoah.fbx";
    const string Target="vrcavatar_aona_astra63";
    const string Param="XenoahFace";
    const string LastKey="Xenoah.AonaPC.LastScene";
    static readonly string[] V="sil PP FF TH DD kk CH SS nn RR aa E ih oh ou".Split(' ');
    static readonly string[] E="Smile Laugh Wink_R Wink_L Surprise Worried Thinking Shy Angry Sad Cry Smug".Split(' ');
    static readonly string[] Labels="微笑み 大笑い ウインク右 ウインク左 驚き 困惑 考え中 照れ 怒り 悲しみ 泣き 得意顔".Split(' ');
    static readonly List<string> cautions=new List<string>();
    static bool working;
    static string log;
    static void Note(string msg){
        Debug.Log("[Xenoah] "+msg);
        if(log!=null)File.AppendAllText(log,DateTime.Now.ToString("HH:mm:ss")+"  "+msg+Environment.NewLine,new UTF8Encoding(true));
    }
    static void Warn(string msg){cautions.Add(msg);Note("WARN  "+msg);}
    static void Require(bool condition,string msg){if(!condition)throw new InvalidOperationException(msg);}

    // Called only via the launcher or the explicit Tools menu.
    [MenuItem("Tools/Xenoah PC/Prepare and local test")]
    public static void Run(){
        if(working)return;
        working=true;
        EditorApplication.delayCall+=Begin;
    }
    static async void Begin(){
        try{
            cautions.Clear();
            var project=Directory.GetParent(Application.dataPath);
            Require(project!=null && string.Equals(project.Name,Target,StringComparison.OrdinalIgnoreCase),"対象プロジェクトは "+Target+" です。");
            Directory.CreateDirectory("Logs");
            log=Path.GetFullPath("Logs/Xenoah-"+DateTime.Now.ToString("yyyyMMdd-HHmmss-fff")+".txt");
            Note("START  "+Application.unityVersion+"  "+EditorUserBuildSettings.activeBuildTarget);
            Require(!EditorApplication.isPlayingOrWillChangePlaymode,"再生を止めてから実行してください。");
            Require(EditorUserBuildSettings.activeBuildTarget==BuildTarget.StandaloneWindows64,"Build Settings で Windows x86_64 に切り替え、再実行してください。");
            Require(File.Exists(Source),"専用フォルダーに Xenoah.fbx がありません。");
            string saved=EditorPrefs.GetString(LastKey+Hash128.Compute(Application.dataPath).ToString(),"");
            bool existing=saved.StartsWith(Dir+"/Run",StringComparison.Ordinal)&&File.Exists(saved);
            if(existing && SceneManager.GetActiveScene().path==saved && SceneManager.sceneCount==1){
                Require(!SceneManager.GetActiveScene().isDirty,"確認シーンに未保存の編集があります。保存後に再実行してください。");
            }else{
                if(!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()){Note("CANCEL  シーン切替を中止しました。");return;}
                if(!existing) {
                    var scene=EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects,NewSceneMode.Single);
                    string folder=AssetDatabase.GenerateUniqueAssetPath(Dir+"/Run");
                    string id=AssetDatabase.CreateFolder(Dir,Path.GetFileName(folder));
                    folder=AssetDatabase.GUIDToAssetPath(id);
                    Require(!String.IsNullOrEmpty(folder),"新規出力先を作成できませんでした。");
                    Note("OUTPUT  "+folder);
                    var avatar=MakeAvatar(folder);
                    var camera=scene.GetRootGameObjects().Select(g=>g.GetComponent<Camera>()).FirstOrDefault(q=>q!=null);
                    if(camera!=null){camera.transform.position=new Vector3(0,.87f,2.6f);camera.transform.rotation=Quaternion.Euler(0,180,0);camera.fieldOfView=41;}
                    Inspect(avatar);
                    saved=folder+"/Xenoah_LocalTest.unity";
                    Require(EditorSceneManager.SaveScene(scene,saved),"確認シーンを保存できませんでした。");
                    AssetDatabase.SaveAssets();
                    EditorPrefs.SetString(LastKey+Hash128.Compute(Application.dataPath).ToString(),saved);
                    Note("SAVED  "+saved);
                }
                EditorSceneManager.OpenScene(saved,OpenSceneMode.Single);
            }
            var items=SceneManager.GetActiveScene().GetRootGameObjects().SelectMany(x=>x.GetComponentsInChildren<VRCAvatarDescriptor>(true)).ToArray();
            Require(items.Length==1&&items[0].gameObject.name=="Xenoah","確認シーン内の対象モデルを特定できません。");
            var root=items[0].gameObject;
            Inspect(root);
            Selection.activeGameObject=root;
            if(SceneView.lastActiveSceneView!=null){
                SceneView.lastActiveSceneView.LookAt(new Vector3(0,.9f,0),Quaternion.Euler(0f,180f,0f),1.2f,true);
            }
            Note("PREPARED  "+saved);
            await LocalTest(root);
            Note("LOCAL_TEST_OK  SDK のローカルテスト処理が終了しました。");
            EditorUtility.DisplayDialog("Xenoah", "ローカルテスト用ビルドが完了しました。VRChat へのアップロードは行っていません。"+
                (cautions.Count>0?"\n設定の確認項目があります。\n"+String.Join("\n",cautions):"")+"\n"+log,"OK");
        }catch(Exception e){
            Exception error=e.GetBaseException();
            Debug.LogException(error);
            Note("STOP  "+error.Message);
            EditorUtility.DisplayDialog("Xenoah | 要確認",error.Message+"\n\n"+log,"OK");
        }finally{working=false;log=null;}
    }

    static GameObject MakeAvatar(string dest){
        string atlas=Dir+"/Textures/Xenoah_Atlas.png";
        var importer=AssetImporter.GetAtPath(Source) as ModelImporter;
        Require(importer!=null,"ModelImporter を取得できません。");
        importer.animationType=ModelImporterAnimationType.Human;
        importer.avatarSetup=ModelImporterAvatarSetup.CreateFromThisModel;
        importer.importBlendShapes=true;
        importer.importAnimation=true;
        importer.optimizeGameObjects=false;
        importer.materialImportMode=ModelImporterMaterialImportMode.None;
        importer.meshCompression=ModelImporterMeshCompression.Off;
        importer.weldVertices=false;
        importer.globalScale=1f;
        importer.SaveAndReimport();
        var model=AssetDatabase.LoadAssetAtPath<GameObject>(Source);
        Require(model!=null,"モデルが読み込めませんでした。");
        // Keep the imported rest skeleton, explicitly map fingers, eyes and all other named human bones.
        var hd=importer.humanDescription;
        var transforms=new HashSet<string>(model.GetComponentsInChildren<Transform>(true).Select(t=>t.name));
        var bones=new List<HumanBone>();
        for(int i=0;i<(int)HumanBodyBones.LastBone;i++){
            var boneName=((HumanBodyBones)i).ToString();
            if(transforms.Contains(boneName)){
                var humanName=HumanTrait.BoneName.FirstOrDefault(n=>n.Replace(" ","")==boneName)??HumanTrait.BoneName[i];
                bones.Add(new HumanBone{humanName=humanName,boneName=boneName,limit=new HumanLimit{useDefaultValues=true}});
            }
        }
        Require(bones.Count==53,"Humanoid の対応数が想定外です。53 本中 "+bones.Count+" 本。");
        if(hd.skeleton!=null && hd.skeleton.Length>0){
            hd.human=bones.ToArray();importer.humanDescription=hd;importer.SaveAndReimport();
        }
        var ti=AssetImporter.GetAtPath(atlas) as TextureImporter;
        Require(ti!=null,"カラーアトラスが見つかりません。");
        ti.sRGBTexture=true;ti.maxTextureSize=2048;ti.mipmapEnabled=true;ti.wrapMode=TextureWrapMode.Clamp;
        ti.textureCompression=TextureImporterCompression.CompressedHQ;ti.SaveAndReimport();
        var tex=AssetDatabase.LoadAssetAtPath<Texture2D>(atlas);
        Require(tex!=null,"カラーアトラスが読み込めません。");
        model=AssetDatabase.LoadAssetAtPath<GameObject>(Source);
        var root=UnityEngine.Object.Instantiate(model);
        root.name="Xenoah";
        root.transform.position=Vector3.zero;
        var all=root.GetComponentsInChildren<Transform>(true);
        Func<string,Transform> bone=n=>all.Single(t=>t.name==n);
        var meshes=root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        var face=meshes.Single(r=>r.sharedMesh!=null&&r.sharedMesh.blendShapeCount==35);
        Mesh m=face.sharedMesh;
        string[] keys=Enumerable.Range(0,m.blendShapeCount).Select(i=>m.GetBlendShapeName(i)).ToArray();
        Func<string,string> key=n=>keys.Single(k=>k==n||k.EndsWith("."+n,StringComparison.Ordinal));
        var expressions=E.Select((n,i)=>key("EXP_"+(i+1).ToString("00")+"_"+n)).ToArray();
        var shader=Shader.Find("Aona/Ink");
        Require(shader!=null,"Aona/Ink シェーダーが見つかりません。");
        var mat=new Material(shader){name="Xenoah",mainTexture=tex};
        AssetDatabase.CreateAsset(mat,dest+"/Xenoah.mat");
        foreach(var r in meshes)r.sharedMaterial=mat;
        var d=root.AddComponent<VRCAvatarDescriptor>();
        var l=bone("LeftEye");var rEye=bone("RightEye");
        var midpoint=(l.position+rEye.position)*.5f;
        d.ViewPosition=root.transform.InverseTransformPoint(midpoint+Vector3.forward*.052f);
        d.lipSync=VRC_AvatarDescriptor.LipSyncStyle.VisemeBlendShape;
        d.VisemeSkinnedMesh=face;
        d.VisemeBlendShapes=V.Select(n=>key("vrc.v_"+n)).ToArray();
        SetEye(new SerializedObject(d),l,rEye,face,Array.IndexOf(keys,key("Blink")));
        var fx=BuildFX(dest,AnimationUtility.CalculateTransformPath(face.transform,root.transform),expressions);
        d.customExpressions=true;d.expressionParameters=MakeParameters(dest);d.expressionsMenu=MakeMenu(dest);
        d.customizeAnimationLayers=true;
        var kinds=new[]{VRCAvatarDescriptor.AnimLayerType.Base,VRCAvatarDescriptor.AnimLayerType.Additive,
            VRCAvatarDescriptor.AnimLayerType.Gesture,VRCAvatarDescriptor.AnimLayerType.Action,VRCAvatarDescriptor.AnimLayerType.FX};
        d.baseAnimationLayers=kinds.Select(t=>new VRCAvatarDescriptor.CustomAnimLayer{
            type=t,isDefault=t!=VRCAvatarDescriptor.AnimLayerType.FX,animatorController=t==VRCAvatarDescriptor.AnimLayerType.FX?fx:null
        }).ToArray();
        AddPonytail(bone("Ponytail1"));
        EditorUtility.SetDirty(d);
        AssetDatabase.SaveAssets();
        var prefab=PrefabUtility.SaveAsPrefabAssetAndConnect(root,dest+"/Xenoah.prefab",InteractionMode.AutomatedAction);
        Require(prefab!=null,"Prefab の保存に失敗しました。");
        return root;
    }
    static void Inspect(GameObject root){
        var a=root.GetComponent<Animator>();
        Require(a!=null&&a.avatar!=null&&a.avatar.isHuman&&a.avatar.isValid,"Rig > Configure で Humanoid の割り当てを確認してください。");
        int count=0;
        for(int i=0;i<(int)HumanBodyBones.LastBone;i++){
            var hb=(HumanBodyBones)i;
            if(hb==HumanBodyBones.Jaw||hb==HumanBodyBones.UpperChest)continue;
            var t=a.GetBoneTransform(hb);
            Require(t!=null&&t.name==hb.ToString(),"Humanoid 割り当ての不一致  "+hb);count++;
        }
        Require(count==53,"Humanoid ボーン数が一致しません。");
        var renderers=root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        Require(renderers.Length==4 && renderers.All(x=>x.sharedMesh!=null&&x.sharedMaterial!=null&&x.sharedMaterial.mainTexture!=null),"4 メッシュの形状・テクスチャ参照を確認してください。");
        var triangles=renderers.Sum(x=>Enumerable.Range(0,x.sharedMesh.subMeshCount).Sum(i=>(long)x.sharedMesh.GetIndexCount(i)/3));
        var importedTriangles=AssetDatabase.LoadAssetAtPath<GameObject>(Source).GetComponentsInChildren<SkinnedMeshRenderer>(true).Sum(r=>(long)r.sharedMesh.GetIndexCount(0)/3);
        Require(triangles>0&&triangles==importedTriangles,"三角形数が想定外です。 "+triangles);
        var d=root.GetComponent<VRCAvatarDescriptor>();var f=d.VisemeSkinnedMesh;
        Require(f!=null&&f.sharedMesh.blendShapeCount==35&&d.VisemeBlendShapes.Length==15&&d.VisemeBlendShapes.All(n=>f.sharedMesh.GetBlendShapeIndex(n)>=0),"口形の参照が一致しません。");
        Require(d.ViewPosition.y>1.40f&&d.ViewPosition.y<1.55f,"視点位置を確認してください。 "+d.ViewPosition);
        Require(d.expressionsMenu!=null&&d.expressionsMenu.controls.Sum(c=>c.subMenu.controls.Count)==12&&d.expressionParameters!=null,"表情メニューの参照が不足しています。");
        var fx=d.baseAnimationLayers.Single(k=>k.type==VRCAvatarDescriptor.AnimLayerType.FX).animatorController as AnimatorController;
        Require(fx!=null&&fx.layers[0].stateMachine.states.Length==13,"FX コントローラーが不完全です。");
        Require(root.GetComponentsInChildren<Transform>(true).All(t=>GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject)==0),"Missing Script が検出されました。");
        Note("CHECK  humanoid="+count+"  meshes="+renderers.Length+"  triangles="+triangles+"  shapes=35  visemes=15  expressions=12  view="+d.ViewPosition.ToString("F3"));
    }

    // Resolve public SDK interfaces by name to keep the project compilable when an older SDK lacks the test API.
    static async Task LocalTest(GameObject root){
        const string manual="VRChat SDK > Show Control Panel でログインと対象を確認し、Builder の Build & Test を実行してください。";
        var api=AppDomain.CurrentDomain.GetAssemblies().SelectMany(assembly=>{
            if(!assembly.GetName().Name.StartsWith("VRC",StringComparison.OrdinalIgnoreCase))return Type.EmptyTypes;
            try{return assembly.GetTypes();}catch(ReflectionTypeLoadException ex){return ex.Types.Where(t=>t!=null).ToArray();}
        }).FirstOrDefault(t=>t.IsInterface&&t.Name=="IVRCSdkAvatarBuilderApi");
        var panel=TypeCache.GetTypesDerivedFrom<EditorWindow>().FirstOrDefault(t=>t.Name=="VRCSdkControlPanel");
        Require(panel!=null&&api!=null,manual);
        var get=panel.GetMethods(BindingFlags.Static|BindingFlags.Public).FirstOrDefault(m=>m.Name=="TryGetBuilder"&&m.IsGenericMethodDefinition&&m.GetGenericArguments().Length==1&&m.GetParameters().Length==1);
        Require(get!=null,manual);
        var find=get.MakeGenericMethod(api);
        var p=new object[]{null};
        if(!(bool)find.Invoke(null,p)){
            EditorApplication.ExecuteMenuItem("VRChat SDK/Show Control Panel");
            for(int j=0;j<40;j++){
                await Task.Delay(250);
                if((bool)find.Invoke(null,p))break;
            }
        }
        Require(p[0]!=null,manual);
        Require(root!=null&&root.scene==SceneManager.GetActiveScene()&&SceneManager.sceneCount==1,"シーンが切り替わったためテストを停止しました。");
        var run=api.GetInterfaces().Concat(new[]{api}).SelectMany(i=>i.GetMethods()).FirstOrDefault(m=>
            m.Name=="BuildAndTest" && typeof(Task).IsAssignableFrom(m.ReturnType) &&
            m.GetParameters().Length>=1 && m.GetParameters()[0].ParameterType==typeof(GameObject) &&
            m.GetParameters().Skip(1).All(q=>q.IsOptional || q.ParameterType==typeof(System.Threading.CancellationToken)));
        Require(run!=null,manual);
        object[] args=run.GetParameters().Select((arg,i)=>i==0?(object)root:arg.ParameterType==typeof(System.Threading.CancellationToken)?(object)System.Threading.CancellationToken.None:Type.Missing).ToArray();
        Note("LOCAL_TEST_START");
        var task=run.Invoke(p[0],args) as Task;
        Require(task!=null,manual);
        await task;
        if(task is Task<bool> result)Require(result.Result,manual);
    }
    static bool SetEnum(SerializedProperty p,string choice){
        if(p==null||p.propertyType!=SerializedPropertyType.Enum)return false;
        int n=Array.FindIndex(p.enumNames,s=>String.Equals(s,choice,StringComparison.OrdinalIgnoreCase));
        if(n<0)return false;
        p.enumValueIndex=n;return true;
    }
    static void SetEye(SerializedObject so,Transform l,Transform r,SkinnedMeshRenderer face,int blink) {
        var c=so.FindProperty("customEyeLookSettings");
        var on=so.FindProperty("enableEyeLook");
        if(c==null||on==null){Warn("Eye Look は同梱手順で設定してください。");return;}
        on.boolValue=true;
        bool good=true;
        void Ref(string k,UnityEngine.Object v){
            var p=c.FindPropertyRelative(k); if(p==null){good=false;return;}p.objectReferenceValue=v;
        }
        Ref("leftEye",l);Ref("rightEye",r);Ref("eyelidsSkinnedMesh",face);
        void Rotation(string k,float x,float y){
            var p=c.FindPropertyRelative(k);
            if(p==null){good=false;return;}
            foreach(Transform t in new[]{l,r}){
                var q=p.FindPropertyRelative(t==l?"left":"right");
                if(q==null){good=false;continue;}
                q.quaternionValue=Quaternion.Inverse(t.parent.rotation)*Quaternion.Euler(x,y,0)*t.rotation;
            }
        }
        Rotation("eyesLookingStraight",0,0);Rotation("eyesLookingUp",-8,0);Rotation("eyesLookingDown",8,0);
        Rotation("eyesLookingLeft",0,-12);Rotation("eyesLookingRight",0,12);
        good &= SetEnum(c.FindPropertyRelative("eyelidType"),"Blendshapes");
        var lids=c.FindPropertyRelative("eyelidsBlendshapes");
        if(lids!=null&&lids.isArray){
            lids.arraySize=3;
            for(int i=0;i<3;i++)lids.GetArrayElementAtIndex(i).intValue=i==0?blink:-1;
        }else good=false;
        so.ApplyModifiedPropertiesWithoutUndo();
        if(!good)Warn("SDK の項目名が異なります。Eye Look の設定を確認してください。");
    }
    static void AddPonytail(Transform root) {
        var t=TypeCache.GetTypesDerivedFrom<MonoBehaviour>().FirstOrDefault(x=>x.FullName=="VRC.SDK3.Dynamics.PhysBone.Components.VRCPhysBone");
        if(t==null){Warn("Ponytail1 に VRC Phys Bone を手動で設定してください。");return;}
        var component=root.gameObject.AddComponent(t);
        var so=new SerializedObject(component);
        var r=so.FindProperty("rootTransform"); if(r!=null)r.objectReferenceValue=root;
        void Set(string n,float v){var p=so.FindProperty(n);if(p!=null && p.propertyType==SerializedPropertyType.Float)p.floatValue=v;}
        Set("pull",.52f);Set("spring",.18f);Set("stiffness",.42f);Set("gravity",.06f);Set("radius",.015f);
        SetEnum(so.FindProperty("limitType"),"Angle");Set("maxAngleX",18);
        so.ApplyModifiedPropertiesWithoutUndo();
    }
    static VRCExpressionParameters MakeParameters(string dir) {
        var p=ScriptableObject.CreateInstance<VRCExpressionParameters>();
        p.parameters=new[]{new VRCExpressionParameters.Parameter{name=Param,valueType=VRCExpressionParameters.ValueType.Int,
            defaultValue=0,saved=false,networkSynced=true}};
        AssetDatabase.CreateAsset(p,dir+"/Parameters.asset");return p;
    }
    static Menu MakeMenu(string dir){
        var menu=ScriptableObject.CreateInstance<Menu>();menu.controls=new List<Menu.Control>();
        for(int i=0;i<2;i++){
            var page=ScriptableObject.CreateInstance<Menu>();page.controls=new List<Menu.Control>();
            for(int j=0;j<6;j++){
                int n=i*6+j;
                page.controls.Add(new Menu.Control{name=Labels[n],type=Menu.Control.ControlType.Toggle,
                    parameter=new Menu.Control.Parameter{name=Param},value=n+1});
            }
            AssetDatabase.CreateAsset(page,dir+"/Face"+(i+1)+".asset");
            menu.controls.Add(new Menu.Control{name="表情 "+(i+1),type=Menu.Control.ControlType.SubMenu,subMenu=page});
        }
        AssetDatabase.CreateAsset(menu,dir+"/Menu.asset");return menu;
    }
    static AnimatorController BuildFX(string dir,string path,string[] keys) {
        var ctrl=AnimatorController.CreateAnimatorControllerAtPath(dir+"/FX.controller");
        ctrl.AddParameter(Param,AnimatorControllerParameterType.Int);
        var sm=ctrl.layers[0].stateMachine;
        var tracking=TypeCache.GetTypesDerivedFrom<StateMachineBehaviour>().FirstOrDefault(t=>t.Name=="VRCAnimatorTrackingControl"&&!t.IsAbstract);
        bool ok=tracking!=null;
        for(int i=0;i<=keys.Length;i++){
            string label=i==0?"Neutral":keys[i-1];
            var clip=new AnimationClip{name=label,frameRate=30};
            for(int j=0;j<keys.Length;j++){
                var curve=AnimationCurve.Constant(0,1/30f,j+1==i?100:0);
                AnimationUtility.SetEditorCurve(clip,EditorCurveBinding.FloatCurve(path,typeof(SkinnedMeshRenderer),"blendShape."+keys[j]),curve);
            }
            AssetDatabase.CreateAsset(clip,dir+"/"+label+".anim");
            var st=sm.AddState(label,new Vector3(330+260*(i/7),60+65*(i%7),0));
            st.motion=clip;st.writeDefaultValues=false;
            if(i==0)sm.defaultState=st;
            if(tracking!=null){
                var bh=st.AddStateMachineBehaviour(tracking);
                var obj=new SerializedObject(bh);
                foreach(string k in new[]{"trackingEyes","trackingMouth"})
                    ok &= SetEnum(obj.FindProperty(k),i==0?"Tracking":"Animation");
                obj.ApplyModifiedPropertiesWithoutUndo();
            }
            var tr=sm.AddAnyStateTransition(st);tr.hasExitTime=false;tr.hasFixedDuration=true;
            tr.duration=.09f;tr.canTransitionToSelf=false;
            tr.AddCondition(AnimatorConditionMode.Equals,i,Param);
        }
        if(!ok)Warn("FX の Tracking Control を手動確認してください。表情中は Eyes と Mouth を Animation、Neutral では Tracking にします。");
        EditorUtility.SetDirty(ctrl);return ctrl;
    }
}
}
#endif
