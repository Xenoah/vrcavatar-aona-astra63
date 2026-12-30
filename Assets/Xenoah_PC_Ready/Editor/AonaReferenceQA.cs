#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3A.Editor;
using VRC.SDKBase.Validation.Performance;
using VRC.SDKBase.Validation.Performance.Stats;
using Object = UnityEngine.Object;

// Editor only. No runtime behaviours or avatar registration are required.
public static class AonaReferenceQA
{
    const string Root = "Assets/Xenoah_PC_Ready/";
    const string Source = Root + "Xenoah.fbx";
    const string Prefab = Root + "Run/Xenoah.prefab";
    const string Local = Root + "Run/Xenoah_LocalTest.unity";
    const string Out = "Proof/unity/";
    const string Log = Out + "verification.txt";
    static void Check(bool valid, string message)
    {
        if (!valid) throw new InvalidOperationException(message);
    }

    static void Note(string text)
    {
        Debug.Log("[Aona] " + text);
        File.AppendAllText(Log, text + "\n");
    }

    static GameObject Model => AssetDatabase.LoadAssetAtPath<GameObject>(Source);
    static Dictionary<string,Transform> Nodes(GameObject go) =>
        go.GetComponentsInChildren<Transform>(true).ToDictionary(x => x.name);

    // v1 stores a separate copy of the rest skeleton in the FBX importer.
    // Retain the explicit 53 human mappings and the limits on the existing rig.
    static void SyncRest()
    {
        var importer = (ModelImporter)AssetImporter.GetAtPath(Source);
        var hd = importer.humanDescription;
        var nodes = Nodes(Model);
        Check(hd.human.Length == 53, "Human mapping count changed");
        int changed = 0;
        for (int j = 1; j < hd.skeleton.Length; j++)
        {
            var t = nodes[hd.skeleton[j].name];
            var old = hd.skeleton[j];
            // The release T-pose contains manual finger corrections relative to the
            // mesh bind pose. Retain those rotations for muscle retargeting.
            if (old.name.EndsWith("Proximal") || old.name.EndsWith("Intermediate") ||
                old.name.EndsWith("Distal")) continue;
            if (Vector3.Distance(old.position, t.localPosition) < .000001f &&
                Vector3.Distance(old.scale, t.localScale) < .00001f &&
                Mathf.Abs(Quaternion.Dot(old.rotation, t.localRotation)) > .9999999f)
                continue;
            hd.skeleton[j].position = t.localPosition;
            hd.skeleton[j].rotation = t.localRotation;
            hd.skeleton[j].scale = t.localScale;
            changed++;
        }
        if (changed > 0)
        {
            importer.humanDescription = hd;
            importer.SaveAndReimport();
        }
        AssetDatabase.ImportAsset(Source,ImportAssetOptions.ForceUpdate | ImportAssetOptions.ForceSynchronousImport);
        Note("Updated skeleton transforms: " + changed);
    }

    // Never recreate the v1 prefab or its FX, expression menus, PhysBone or scene links.
    static void SyncPrefab()
    {
        SyncRest();
        var model = Model;
        var src = Nodes(model);
        var avatar = model.GetComponent<Animator>().avatar;
        Check(avatar && avatar.isValid && avatar.isHuman, "Invalid model avatar");
        var mat = AssetDatabase.LoadAssetAtPath<Material>(Root + "Run/Xenoah.mat");
        var shader = AssetDatabase.LoadAssetAtPath<Shader>(Root + "AonaInk.shader");
        Check(shader && shader.isSupported && !ShaderUtil.ShaderHasError(shader), "Shader error");
        mat.shader = shader;
        EditorUtility.SetDirty(mat);
        AssetDatabase.SaveAssets();

        var go = PrefabUtility.LoadPrefabContents(Prefab);
        try
        {
            var dst = Nodes(go);
            foreach (var entry in src)
            {
                var t = entry.Value;
                if (t == model.transform) continue;
                var q = dst[entry.Key];
                Check(q.parent.name == t.parent.name, "Parent changed: " + q.name);
                q.SetLocalPositionAndRotation(t.localPosition, t.localRotation);
                q.localScale = t.localScale;
            }
            go.GetComponent<Animator>().avatar = avatar;
            // Keep auxiliary bones in their existing relative order. Never reparent.
            foreach (var side in new[] { "Left", "Right" })
            {
                var upper = dst[side + "UpperLeg"];
                var lower = dst[side + "LowerLeg"];
                var foot = dst[side + "Foot"];
                Check(lower.parent == upper && foot.parent == lower, side + " leg hierarchy changed");
                if (lower.GetSiblingIndex() != 0) lower.SetAsFirstSibling();
                if (foot.GetSiblingIndex() != 0) foot.SetAsFirstSibling();
            }
            foreach (var s in model.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var d = dst[s.name].GetComponent<SkinnedMeshRenderer>();
                d.sharedMesh = s.sharedMesh;
                d.sharedMaterials = new[] { mat };
                d.bones = s.bones.Select(t => dst[t.name]).ToArray();
                d.rootBone = dst[s.rootBone.name];
                d.localBounds = s.localBounds;
                for (int j=0; j<d.sharedMesh.blendShapeCount; j++) d.SetBlendShapeWeight(j,0);
            }
            var desc = go.GetComponent<VRCAvatarDescriptor>();
            var left = dst["LeftEye"];
            var right = dst["RightEye"];
            // Gaze pivots sit behind the independent irises. Use pupil height but
            // keep the Standard v1.0.1 first-person depth in avatar coordinates.
            var view = go.transform.InverseTransformPoint(.5f * (left.position + right.position));
            view.z = .10453625f;
            desc.ViewPosition = view;
            var face = desc.VisemeSkinnedMesh;
            int blink = face.sharedMesh.GetBlendShapeIndex("Blink");
            Check(blink >= 0, "Missing blink");
            var so = new SerializedObject(desc);
            var eyes = so.FindProperty("customEyeLookSettings");
            eyes.FindPropertyRelative("eyelidsBlendshapes").GetArrayElementAtIndex(0).intValue = blink;
            void Gaze(string name, float pitch, float yaw)
            {
                var pose = eyes.FindPropertyRelative("eyesLooking" + name);
                foreach (var eye in new[] { left, right })
                    pose.FindPropertyRelative(eye == left ? "left" : "right").quaternionValue =
                        Quaternion.Inverse(eye.parent.rotation) * Quaternion.Euler(pitch,yaw,0) * eye.rotation;
            }
            Gaze("Straight",0,0); Gaze("Up",-8,0); Gaze("Down",8,0);
            Gaze("Left",0,-12); Gaze("Right",0,12);
            so.ApplyModifiedPropertiesWithoutUndo();
            AonaCoatDynamics.Configure(go);
            PrefabUtility.SaveAsPrefabAsset(go, Prefab, out bool saved);
            Check(saved, "Prefab write failed");
        }
        finally { PrefabUtility.UnloadPrefabContents(go); }
    }

    static GameObject Open()
    {
        var scene = EditorSceneManager.OpenScene(Local);
        var go = scene.GetRootGameObjects().Single(x => x.GetComponent<VRCAvatarDescriptor>());
        var pm = go.GetComponent<VRC.Core.PipelineManager>();
        Check(pm && string.IsNullOrEmpty(pm.blueprintId), "Requires unlinked local scene");
        return go;
    }

    static void Audit(GameObject go)
    {
        var a = go.GetComponent<Animator>();
        var desc = go.GetComponent<VRCAvatarDescriptor>();
        Check(a.avatar && a.avatar.isValid && a.avatar.isHuman, "Invalid scene Avatar");
        int mapped = 0;
        var digits = new HashSet<Transform>();
        for (int i = 0; i < (int)HumanBodyBones.LastBone; i++)
        {
            var bone = (HumanBodyBones)i;
            if (bone == HumanBodyBones.Jaw || bone == HumanBodyBones.UpperChest) continue;
            var t = a.GetBoneTransform(bone);
            Check(t && t.name == bone.ToString(), "Mapping missing: " + bone);
            mapped++;
            if (bone >= HumanBodyBones.LeftThumbProximal && bone <= HumanBodyBones.RightLittleDistal)
                digits.Add(t);
        }
        Check(mapped == 53 && digits.Count == 30, "Unexpected mapped count");
        void CheckLeg(HumanBodyBones thigh, HumanBodyBones shin, HumanBodyBones ankle)
        {
            var upper = a.GetBoneTransform(thigh);
            var lower = a.GetBoneTransform(shin);
            var foot = a.GetBoneTransform(ankle);
            Check(lower.parent == upper && lower.GetSiblingIndex() == 0, shin + " must be first child of " + thigh);
            Check(foot.parent == lower && foot.GetSiblingIndex() == 0, ankle + " must be first child of " + shin);
            Note($"Humanoid first-child PASS: {thigh} -> {shin} [{lower.GetSiblingIndex()}] -> {ankle} [{foot.GetSiblingIndex()}]");
        }
        CheckLeg(HumanBodyBones.LeftUpperLeg, HumanBodyBones.LeftLowerLeg, HumanBodyBones.LeftFoot);
        CheckLeg(HumanBodyBones.RightUpperLeg, HumanBodyBones.RightLowerLeg, HumanBodyBones.RightFoot);
        Note("Humanoid valid; mapped=" + mapped + ", eye view (m)=" + desc.ViewPosition.ToString("F4"));
        var fx = desc.baseAnimationLayers.Single(x => x.type == VRCAvatarDescriptor.AnimLayerType.FX).animatorController;
        int clips = fx.animationClips.Distinct().Count(x => x.name.StartsWith("EXP_"));
        int items = desc.expressionsMenu.controls.Sum(c => c.subMenu.controls.Count);
        Check(clips == 12 && items == 12 && desc.VisemeBlendShapes.Length == 15, "v1 expression setup changed");
        Note("FX expressions=" + clips + ", menu entries=" + items + ", visemes=" + desc.VisemeBlendShapes.Length);
        Check(go.GetComponentsInChildren<Transform>().All(t =>
            GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(t.gameObject) == 0), "Missing scripts");
        int illegal = VRC.SDK3.Validation.AvatarValidation.FindIllegalComponents(go).Count();
        Check(illegal == 0, "Illegal components: " + illegal);
        int pony = go.GetComponentsInChildren<MonoBehaviour>().Count(c =>
            c.name == "Ponytail1" && c.GetType().Name == "VRCPhysBone");
        Check(pony == 1, "Ponytail PhysBone missing");
        AonaCoatDynamics.Validate(go);
        Note("Coat PhysBone chains=4, active links=8, static settings and weights checked");
        Note("Missing scripts=0, SDK illegal components=0, ponytail PhysBone=1");
        var skin = go.GetComponentsInChildren<SkinnedMeshRenderer>();
        Check(skin.Length == 4, "Unexpected mesh count");
        Check(skin.All(r => r.sharedMesh.blendShapeCount == (r.name == "Face" ? 35 : 0)), "Unexpected blend shapes");
        float bindError = 0;
        var influences = digits.ToDictionary(t => t, t => 0);
        int tris = 0, vertices = 0;
        float error = 0;
        foreach (var sm in skin)
        {
            var mesh = sm.sharedMesh;
            var bones = sm.bones;
            Check(mesh && mesh.subMeshCount == 1 && sm.sharedMaterial.mainTexture, "Material slots: " + sm.name);
            Check(bones.Length == mesh.bindposes.Length && bones.All(t => t), "Bad bone list: " + sm.name);
            var rest = mesh.bindposes;
            for (int j = 0; j < bones.Length; j++)
            {
                var delta = sm.transform.worldToLocalMatrix * bones[j].localToWorldMatrix * rest[j];
                bindError = Mathf.Max(bindError,delta.MultiplyPoint3x4(Vector3.zero).magnitude);
            }
            var weights = mesh.boneWeights;
            Check(weights.Length == mesh.vertexCount, "Missing weights: " + sm.name);
            foreach (var w in weights)
            {
                var sum = w.weight0 + w.weight1 + w.weight2 + w.weight3;
                Check(sum > 0 && Mathf.Abs(sum - 1) < .001f, "Unnormalised vertex");
                error = Mathf.Max(error, Mathf.Abs(sum - 1));
                void Count(int id, float wt)
                {
                    if (wt > .001f && digits.Contains(bones[id])) influences[bones[id]]++;
                }
                Count(w.boneIndex0,w.weight0); Count(w.boneIndex1,w.weight1);
                Count(w.boneIndex2,w.weight2); Count(w.boneIndex3,w.weight3);
            }
            int n = (int)mesh.GetIndexCount(0) / 3;
            tris += n; vertices += mesh.vertexCount;
            Note($"{sm.name} v={mesh.vertexCount} triangles={n} bones={bones.Length} shapes={mesh.blendShapeCount}");
        }
        Note($"Worst bind pose residual at origin={bindError*1000:F5} mm");
        Check(bindError < .001f,"Bind pose offset exceeds 1 mm");
        Check(influences.Values.Min() > 0, "Digit missing skin weight");
        Note($"Total v={vertices}, triangles={tris}, max weight error={error:G5}, min finger influence count={influences.Values.Min()}");
        File.WriteAllLines(Out + "finger-influences.csv", new[] { "bone,weightedVertices" }.Concat(
            influences.OrderBy(x => x.Key.name).Select(x => x.Key.name + "," + x.Value)));
    }

    static void Point(GameObject go)
    {
        var nodes = Nodes(go);
        void Turn(string name, float angle, Vector3 axis)
        {
            var t = nodes[name];
            t.rotation = Quaternion.AngleAxis(angle, axis) * t.rotation;
        }

        // Solve the two arm triangles in world space. Preserve the lengths of all bones.
        void Arm(string side, Vector3 target, Vector3 hint, Vector3 point, Vector3 thumb, Vector3 palm)
        {
            var up = nodes[side + "UpperArm"];
            var low = nodes[side + "LowerArm"];
            var hand = nodes[side + "Hand"];
            var index = nodes[side + "IndexProximal"];
            var little = nodes[side + "LittleProximal"];
            var middle = nodes[side + "MiddleProximal"];
            float a = Vector3.Distance(up.position,low.position);
            float b = Vector3.Distance(low.position,hand.position);
            Vector3 delta = target - up.position;
            float c = Mathf.Clamp(delta.magnitude, Mathf.Abs(a-b)+.001f, a+b-.001f);
            Vector3 axis = delta.normalized;
            Vector3 bend = Vector3.ProjectOnPlane(hint - up.position,axis).normalized;
            float run = (a*a-b*b+c*c)/(2*c);
            Vector3 elbow = axis * run + bend * Mathf.Sqrt(Mathf.Max(0,a*a-run*run));
            up.rotation = Quaternion.FromToRotation(low.position - up.position, elbow) * up.rotation;
            low.rotation = Quaternion.FromToRotation(hand.position - low.position, target - low.position) * low.rotation;
            var rest = Quaternion.LookRotation(middle.position - hand.position, index.position - little.position);
            hand.rotation = Quaternion.LookRotation(point,thumb) * Quaternion.Inverse(rest) * hand.rotation;
            var curl = Vector3.Cross(point, palm).normalized;
            foreach (var digit in new[] { "Index", "Middle", "Ring", "Little" })
            {
                bool bent = side == "Left" && digit != "Index";
                Turn(side + digit + "Proximal", bent ? 66 : 3, curl);
                Turn(side + digit + "Intermediate", bent ? 86 : 5, curl);
                Turn(side + digit + "Distal", bent ? 48 : 4, curl);
            }
            if (side == "Left")
            {
                Turn("LeftThumbProximal",42,curl);
                Turn("LeftThumbIntermediate",33,palm);
                Turn("LeftThumbDistal",28,palm);
            }
        }

        Arm("Left", new Vector3(-.279f,1.18f,.222f), new Vector3(-.268f,1.026f,.05f),
            new Vector3(-.15f,1,.05f), new Vector3(1,.1f,-.32f), new Vector3(.3f,0,1));
        Arm("Right", new Vector3(.224f,.907f,.145f), new Vector3(.332f,1.04f,.081f),
            new Vector3(-1,-.16f,.14f), Vector3.up, Vector3.back);
        Turn("RightUpperLeg",6.5f,Vector3.forward);
        Turn("LeftUpperLeg",-4,Vector3.forward);
        Turn("RightFoot",-6.5f,Vector3.forward);
        Turn("LeftFoot",4,Vector3.forward);
        Turn("RightFoot",9,Vector3.up);
        Turn("LeftFoot",-17,Vector3.up);
        Turn("Head",6,Vector3.up);
        Turn("LeftEye",7,Vector3.up);
        Turn("RightEye",7,Vector3.up);
        var desc = go.GetComponent<VRCAvatarDescriptor>();
        var face = desc.VisemeSkinnedMesh;
        face.SetBlendShapeWeight(face.sharedMesh.GetBlendShapeIndex("EXP_01_Smile"),100);
    }

    // A second set of same-scale orthographic captures, composed directly from the camera targets.
    sealed class ReviewSheet : IDisposable
    {
        readonly Texture2D pixels;
        public ReviewSheet(int width = 3300, int height = 1080) =>
            pixels = new Texture2D(width,height,TextureFormat.RGB24,false);
        public void Add(int x, int width, int height, int y = 0) =>
            pixels.ReadPixels(new Rect(0,0,width,height),x,y,false);
        public void Write(string name = "Aona-Unity-views")
        {
            pixels.Apply();
            File.WriteAllBytes(Out + name + ".png", pixels.EncodeToPNG());
        }
        public void Dispose() => Object.DestroyImmediate(pixels);
    }

    static void Render(GameObject go)
    {
        var cam = Camera.main;
        Check(cam != null, "Missing LocalTest camera");
        var skin = go.GetComponentsInChildren<SkinnedMeshRenderer>();
        foreach (var r in skin) r.updateWhenOffscreen = true;
        cam.orthographic = true;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(.81f,.87f,.91f);
        cam.nearClipPlane = .1f;
        cam.farClipPlane = 12;
        cam.allowHDR = false;
        cam.allowMSAA = true;

        using var sheet = new ReviewSheet();
        using var detail = new ReviewSheet(2880,960);
        using var faces = new ReviewSheet(2240,1536);
        void Shot(string name, float angle, Vector3 center, float halfHeight, int w, int h, int column = -1, ReviewSheet destination = null, float pitch = 0, int row = 0)
        {
            cam.backgroundColor = (column == 0 && destination == null) || (destination != null && column == 960) ? new Color(.80f,.865f,.905f) : new Color(.884f,.918f,.948f);
            cam.orthographicSize = halfHeight;
            cam.aspect = (float)w/h;
            cam.transform.position = center + Quaternion.Euler(-pitch,angle,0) * Vector3.forward * 4;
            cam.transform.LookAt(center, Vector3.up);
            var old = RenderTexture.active;
            var rt = RenderTexture.GetTemporary(w,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
            var tex = new Texture2D(w,h,TextureFormat.RGB24,false);
            try
            {
                cam.targetTexture = rt;
                cam.Render();
                RenderTexture.active = rt;
                if (column >= 0)
                {
                    (destination ?? sheet).Add(column,w,h,row);
                    return;
                }
                tex.ReadPixels(new Rect(0,0,w,h),0,0);
                tex.Apply();
                File.WriteAllBytes(Out + name + ".png", tex.EncodeToPNG());
            }
            finally
            {
                cam.targetTexture = null;
                RenderTexture.active = old;
                RenderTexture.ReleaseTemporary(rt);
                Object.DestroyImmediate(tex);
            }
        }
        var center = new Vector3(0,.835f,0);
        Shot(null,0,center,.925f,1080,1080,720);
        Shot(null,90,center,.925f,420,1080,1800);
        Shot(null,180,center,.925f,1080,1080,2220);
        Shot("Unity-front",0,center,.92f,1600,1600);
        Shot("Unity-side",90,center,.92f,960,1600);
        Shot("Unity-back",180,center,.92f,1600,1600);
        var eyes = go.GetComponent<VRCAvatarDescriptor>().ViewPosition;
        Shot("Unity-face",0,eyes + Vector3.up*.012f,.232f,1280,1024);
        Shot(null,17,new Vector3(0,1.13f,.04f),.218f,960,960,0,detail,4);
        Shot(null,-12,new Vector3(0,.802f,.06f),.223f,960,960,960,detail,6);
        Shot(null,33,new Vector3(0,.155f,.055f),.214f,960,960,1920,detail,15);
        detail.Write("Aona-Unity-tailoring");

        var poseNodes = go.GetComponentsInChildren<Transform>();
        var bindLocal = poseNodes.Select(t => (t.localPosition, t.localRotation, t.localScale)).ToArray();
        var descriptor = go.GetComponent<VRCAvatarDescriptor>();
        var clips = descriptor.baseAnimationLayers.Single(layer => layer.type == VRCAvatarDescriptor.AnimLayerType.FX)
            .animatorController.animationClips.Distinct().Where(c => c.name.StartsWith("EXP_")).OrderBy(c => c.name).ToArray();
        Check(clips.Length == 12, "The reference sheet requires 12 expression clips");
        for (int i=0; i<clips.Length; i++)
        {
            clips[i].SampleAnimation(go, clips[i].length*.5f);
            // A sampled Humanoid clip can also set the root motion to zero.
            // Isolate only the expression channels, as in the v1 motion test.
            for (int j = 0; j < poseNodes.Length; j++)
            {
                poseNodes[j].SetLocalPositionAndRotation(bindLocal[j].localPosition,bindLocal[j].localRotation);
                poseNodes[j].localScale = bindLocal[j].localScale;
            }
            Check(descriptor.VisemeSkinnedMesh.GetBlendShapeWeight(
                descriptor.VisemeSkinnedMesh.sharedMesh.GetBlendShapeIndex(clips[i].name))>99,
                "Missing expression " + clips[i].name);
            PoseRender(false,i);
        }
        faces.Write("Aona-Unity-faces");
        var face = descriptor.VisemeSkinnedMesh;
        for (int i=0; i<face.sharedMesh.blendShapeCount; i++) face.SetBlendShapeWeight(i,0);

        var all = go.GetComponentsInChildren<Transform>();
        var rotations = all.Select(t => t.localRotation).ToArray();
        var nodes = Nodes(go);
        foreach (var side in new[] { "Left", "Right" })
        {
            float sign = side == "Left" ? -1 : 1;
            var a = nodes[side+"UpperArm"];
            var b = nodes[side+"LowerArm"];
            var h = nodes[side+"Hand"];
            var outward = new Vector3(sign*Mathf.Tan(6*Mathf.Deg2Rad),-1,0);
            a.rotation = Quaternion.FromToRotation(b.position-a.position,outward)*a.rotation;
            var relaxed = outward + Mathf.Tan(14*Mathf.Deg2Rad)*Vector3.forward;
            b.rotation = Quaternion.FromToRotation(h.position-b.position,relaxed)*b.rotation;
            Check(h.position.y > .6f && h.position.y < 1,"Unexpected lowered wrist height");
            Note($"{side} lowered elbow angle to vertical={Vector3.Angle(Vector3.down,b.position-a.position):F2}, wrist={h.position:F4}");
        }
        PoseRender(false);
        for (int j=0; j<all.Length; j++) all[j].localRotation = rotations[j];
        Point(go);
        PoseRender(true);

        void PoseRender(bool pointing, int expression = -1)
        {
            // Render the exact post-skin vertices because a batch render can reuse the
            // previous pose's GPU skinning buffer across multiple Camera.Render calls.
            var baked = new List<Mesh>();
            var copies = new List<GameObject>();
            try
            {
                foreach (var sm in skin)
                {
                    var mesh = new Mesh();
                    baked.Add(mesh);
                    sm.BakeMesh(mesh);
                    var copy = new GameObject("Current pose");
                    copies.Add(copy);
                    copy.transform.SetPositionAndRotation(sm.transform.position,sm.transform.rotation);
                    copy.transform.localScale = sm.transform.lossyScale;
                    copy.AddComponent<MeshFilter>().sharedMesh = mesh;
                    copy.AddComponent<MeshRenderer>().sharedMaterials = sm.sharedMaterials;
                    sm.enabled = false;
                }
                if (expression >= 0)
                {
                    Shot(null,0,eyes+new Vector3(.032f,.009f,0),.241f,560,512,
                        560*(expression%4),faces,0,512*(2-expression/4));
                    return;
                }
                if (!pointing)
                {
                    Shot("Unity-lowered",0,center,.902f,1050,1600);
                    Shot("Unity-lowered-quarter",36,new Vector3(0,1.012f,0),.411f,1100,1280);
                    return;
                }
                Shot(null,18,center,.925f,720,1080,0);
                sheet.Write();
                Shot("Unity-point",18,center,.89f,1200,1800);
                Shot("Unity-expression",18,eyes + Vector3.up*.012f,.232f,1280,1024);
            }
            finally
            {
                foreach (var sm in skin) sm.enabled = true;
                foreach (var copy in copies) Object.DestroyImmediate(copy);
                foreach (var mesh in baked) Object.DestroyImmediate(mesh);
            }
        }
    }

    static void ReportPerformance(GameObject go)
    {
        // false selects the PC thresholds used by the SDK control panel.
        AvatarPerformanceStats.Initialize();
        var stats = new AvatarPerformanceStats(false);
        var descriptor = go.GetComponent<VRCAvatarDescriptor>();
        AvatarPerformance.CalculatePerformanceStats(descriptor.Name,go,stats,false);
        var meshes = go.GetComponentsInChildren<SkinnedMeshRenderer>(true);
        int unique = meshes.SelectMany(m => m.sharedMaterials).Where(m => m).Distinct().Count();
        var rank = stats.GetPerformanceRatingForCategory(AvatarPerformanceCategory.Overall);
        var lines = new List<string>
        {
            $"SDK PC overall={rank}, triangles={stats.polyCount}, bones={stats.boneCount}",
            $"Skinned meshes={stats.skinnedMeshCount}, material slots={stats.materialCount}, unique materials={unique}",
            $"PhysBone components={stats.physBone?.componentCount}, affected transforms={stats.physBone?.transformCount}, colliders={stats.physBone?.colliderCount}, collision checks={stats.physBone?.collisionCheckCount}",
            $"Texture memory (SDK MB)={stats.textureMegabytes}"
        };
        foreach (var category in new[] {
            AvatarPerformanceCategory.PolyCount, AvatarPerformanceCategory.AABB,
            AvatarPerformanceCategory.SkinnedMeshCount, AvatarPerformanceCategory.MaterialCount,
            AvatarPerformanceCategory.BoneCount, AvatarPerformanceCategory.PhysBoneComponentCount,
            AvatarPerformanceCategory.PhysBoneTransformCount, AvatarPerformanceCategory.PhysBoneColliderCount,
            AvatarPerformanceCategory.PhysBoneCollisionCheckCount })
            lines.Add(category + "=" + stats.GetPerformanceRatingForCategory(category));
        Directory.CreateDirectory(Out);
        File.WriteAllLines(Out+"performance.txt",lines);
        Debug.Log("[Aona] " + string.Join(" | ",lines));
        Check(stats.skinnedMeshCount == meshes.Length && stats.materialCount == meshes.Sum(m => m.sharedMaterials.Length),
            "SDK statistics do not agree with the current avatar");
    }

    public static void MeasurePerformance()
    {
        Check(Application.isBatchMode, "Run in a dedicated editor batch process");
        ReportPerformance(Open());
    }

    // Deterministic skinning probe. This does not simulate a live PhysBone solver.
    static void TestPonytail(GameObject go)
    {
        var nodes = Nodes(go);
        var root = nodes["Ponytail1"];
        var hair = nodes["Hair"].GetComponent<SkinnedMeshRenderer>();
        var component = root.GetComponents<MonoBehaviour>().Single(c => c && c.GetType().Name == "VRCPhysBone");
        var start = new SerializedObject(component).FindProperty("rootTransform");
        Check(component.enabled && start != null && start.objectReferenceValue == root, "Ponytail root mismatch");
        var chain = Enumerable.Range(1,6).Select(j => nodes["Ponytail"+j]).ToArray();
        var weights = hair.sharedMesh.boneWeights;
        var lines = new List<string>{"bone,head_local_x,head_local_y,head_local_z,weighted_vertices"};
        for (int j=0; j<chain.Length; j++)
        {
            var t = chain[j];
            Check(t.parent == (j==0 ? nodes["Head"] : chain[j-1]), "Ponytail hierarchy mismatch");
            int id = Array.IndexOf(hair.bones,t);
            Check(id >= 0, "Bone missing from hair binding");
            int count = weights.Count(w => (w.boneIndex0 == id && w.weight0 > .001f) ||
                (w.boneIndex1 == id && w.weight1 > .001f) ||
                (w.boneIndex2 == id && w.weight2 > .001f) ||
                (w.boneIndex3 == id && w.weight3 > .001f));
            var pos = nodes["Head"].InverseTransformPoint(t.position);
            lines.Add(FormattableString.Invariant($"{t.name},{pos.x:F6},{pos.y:F6},{pos.z:F6},{count}"));
        }
        var mesh = new Mesh();
        var rot = root.localRotation;
        try
        {
            hair.BakeMesh(mesh);
            var rest = mesh.vertices;
            root.rotation = Quaternion.AngleAxis(8,Vector3.forward)*root.rotation;
            hair.BakeMesh(mesh);
            var dist = rest.Zip(mesh.vertices,Vector3.Distance).ToArray();
            root.localRotation = rot;
            hair.BakeMesh(mesh);
            float residual = rest.Zip(mesh.vertices,Vector3.Distance).Max();
            Check(dist.Max()>.002f && residual<.0001f,"Ponytail probe did not move or restore");
            Directory.CreateDirectory(Out);
            File.WriteAllLines(Out + "ponytail.csv",lines);
            Note($"Ponytail PhysBone enabled, root valid, chain=6, rotation=8 deg, >0.05mm vertices={dist.Count(d => d>.00005f)}, max={dist.Max()*1000:F3} mm, residual={residual*1000:F5} mm");
        }
        finally { root.localRotation=rot; Object.DestroyImmediate(mesh); }
    }

    // Derive the camera transforms from fixed world coordinates so that revisions
    // can be compared even when the descriptor's eye position changes.
    const string Revision = "Proof/alpha2/";
    const int Panel = 840, Height = 680;
    static void CompareDetails(bool before, bool head = false, bool ears = false)
    {
        var folder = Revision + (before ? "before/" : "after/");
        Directory.CreateDirectory(folder);
        string file = ears ? "Aona-ears.png" : head ? "Aona-ponytail.png" : "Aona-details.png";
        string png = folder + file;
        if (before) Check(!File.Exists(png),"The baseline capture already exists");
        var go = Open();
        var face = go.GetComponent<VRCAvatarDescriptor>().VisemeSkinnedMesh;
        var cam = Camera.main;
        var skin = go.GetComponentsInChildren<SkinnedMeshRenderer>();
        cam.orthographic = true;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(.884f,.918f,.948f);
        cam.nearClipPlane = .1f;
        cam.farClipPlane = 12;
        cam.allowHDR = false;
        cam.allowMSAA = true;
        cam.aspect = (float)Panel/Height;
        var dest = new Texture2D(Panel*3, Height, TextureFormat.RGB24, false);
        void Shot(int column, float angle, Vector3 center, float size)
        {
            var old = RenderTexture.active;
            var rt = RenderTexture.GetTemporary(Panel,Height,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
            var baked = new List<Mesh>();
            var copies = new List<GameObject>();
            try
            {
                cam.orthographicSize = size;
                cam.transform.position = center + Quaternion.Euler(0,angle,0)*Vector3.forward*4;
                cam.transform.LookAt(center,Vector3.up);
                foreach (var sm in skin)
                {
                    var mesh = new Mesh();
                    baked.Add(mesh);
                    sm.BakeMesh(mesh);
                    var copy = new GameObject("Detail check");
                    copies.Add(copy);
                    copy.transform.SetPositionAndRotation(sm.transform.position,sm.transform.rotation);
                    copy.transform.localScale = sm.transform.lossyScale;
                    copy.AddComponent<MeshFilter>().sharedMesh = mesh;
                    copy.AddComponent<MeshRenderer>().sharedMaterials = sm.sharedMaterials;
                    sm.enabled = false;
                }
                cam.targetTexture = rt;
                cam.Render();
                RenderTexture.active = rt;
                dest.ReadPixels(new Rect(0,0,Panel,Height),Panel*column,0,false);
            }
            finally
            {
                cam.targetTexture = null;
                RenderTexture.active = old;
                RenderTexture.ReleaseTemporary(rt);
                foreach (var sm in skin) sm.enabled = true;
                foreach (var copy in copies) Object.DestroyImmediate(copy);
                foreach (var mesh in baked) Object.DestroyImmediate(mesh);
            }
        }
        try
        {
            if (ears)
            {
                Shot(0,-86,new Vector3(-.14f,1.424f,.012f),.062f);
                Shot(1,51,new Vector3(.14f,1.424f,.012f),.07f);
                Shot(2,91,new Vector3(.14f,1.424f,.012f),.062f);
            }
            else if (head)
            {
                Shot(0,0,new Vector3(.038f,1.433f,0),.266f);
                Shot(1,90,new Vector3(0,1.433f,0),.266f);
                Shot(2,180,new Vector3(.038f,1.433f,0),.266f);
            }
            else
            {
                int blink=face.sharedMesh.GetBlendShapeIndex("Blink");
                int cry=face.sharedMesh.GetBlendShapeIndex("EXP_11_Cry");
                Check(blink>=0 && cry>=0,"Missing eye or crying expression");
                face.SetBlendShapeWeight(blink,50);
                Shot(0,18,new Vector3(0,1.466f,.121f),.092f);
                face.SetBlendShapeWeight(blink,0);
                face.SetBlendShapeWeight(cry,100);
                Shot(1,0,new Vector3(0,1.438f,.11f),.145f);
                face.SetBlendShapeWeight(cry,0);
                Point(go);
                Shot(2,18,new Vector3(-.148f,1.23f,.03f),.13f);
            }
            dest.Apply();
            File.WriteAllBytes(png,dest.EncodeToPNG());

            if (ears) { File.WriteAllBytes(Out+"Aona-Unity-ears.png",dest.EncodeToPNG()); return; }
            if (before) return;
            var baseline = new Texture2D(2,2,TextureFormat.RGB24,false);
            var both = new Texture2D(Panel*3,Height*2,TextureFormat.RGB24,false);
            try
            {
                Check(baseline.LoadImage(File.ReadAllBytes(Revision+"before/"+file)) &&
                    baseline.width==dest.width && baseline.height==dest.height, "Incompatible baseline");
                both.SetPixels32(0,Height,Panel*3,Height,baseline.GetPixels32());
                both.SetPixels32(0,0,Panel*3,Height,dest.GetPixels32());
                both.Apply();
                File.WriteAllBytes(Revision+(head ? "Aona-Unity-ponytail.png" : "Aona-Unity-comparison.png"),both.EncodeToPNG());
            }
            finally { Object.DestroyImmediate(baseline); Object.DestroyImmediate(both); }
        }
        finally { Object.DestroyImmediate(dest); }
    }

    public static void CaptureBefore()
    {
        Check(Application.isBatchMode, "Run in a dedicated editor batch process");
        CompareDetails(true);
    }

    public static void CapturePonytailBefore()
    {
        Check(Application.isBatchMode, "Run in a dedicated editor batch process");
        CompareDetails(true,true);
    }

    // Audit scene bindings only. This method neither builds nor changes either scene.
    static void VerifyUploadReady()
    {
        var scene = EditorSceneManager.OpenScene(Root+"Run/Xenoah_UploadReady.unity");
        var go = scene.GetRootGameObjects().Single(x => x.GetComponent<VRCAvatarDescriptor>());
        var pm = go.GetComponent<VRC.Core.PipelineManager>();
        Check(pm && string.IsNullOrEmpty(pm.blueprintId),"UploadReady must be unlinked");
        Check(PrefabUtility.GetPrefabAssetPathOfNearestInstanceRoot(go)==Prefab,
              "UploadReady uses the wrong prefab");
        var model = Model;
        var src = Nodes(model);
        var dst = Nodes(go);
        Check(go.GetComponent<Animator>().avatar == model.GetComponent<Animator>().avatar,
              "UploadReady uses the wrong Humanoid");
        foreach (var skin in model.GetComponentsInChildren<SkinnedMeshRenderer>())
            Check(dst[skin.name].GetComponent<SkinnedMeshRenderer>().sharedMesh==skin.sharedMesh,
                  "Mesh override on "+skin.name);
        for (int j=1;j<=6;j++)
        {
            var name="Ponytail"+j;
            Check(Vector3.Distance(src[name].localPosition,dst[name].localPosition)<.00001f &&
                  Mathf.Abs(Quaternion.Dot(src[name].localRotation,dst[name].localRotation))>.99999f,
                  "Mismatched ponytail transform on "+name);
        }
        AonaCoatDynamics.Validate(go);
        foreach (var side in new[]{"Left","Right"})
        foreach (var panel in new[]{"Front","Back"})
        foreach (int link in new[]{1,2})
        {
            var name=side+"Coat"+panel+link;
            Check(Vector3.Distance(src[name].localPosition,dst[name].localPosition)<.00001f &&
                  Mathf.Abs(Quaternion.Dot(src[name].localRotation,dst[name].localRotation))>.99999f,
                  "Mismatched coat transform on "+name);
        }
        Note("UploadReady linked to updated prefab, meshes, coat, ponytail and Humanoid; source unlinked");
    }

    public static void VerifyRevision()
    {
        Verify();
        CompareDetails(false);
        CompareDetails(false,true);
        CompareDetails(false,false,true);
        VerifyUploadReady();
        Open();
        AonaGestureQA.Check();
    }

    static void Begin()
    {
        Check(Application.isBatchMode, "Use in a separate editor batch job");
        Directory.CreateDirectory(Out);
        File.WriteAllText(Log, "Unity " + Application.unityVersion + ", " + Local + "\n");
    }

    public static void Preview()
    {
        Begin();
        SyncPrefab();
        var go = Open();
        Render(go);
        var check = Open();
        Audit(check);
        TestPonytail(check);
        ReportPerformance(check);
    }

    public static void Verify()
    {
        Preview();
        AonaMotionQA.Check.Run();
        var result = File.ReadAllLines("Logs/Aona-Motion-QA-v2/result.txt");
        File.WriteAllLines(Out + "motion.txt",result);
        Check(result.Last().StartsWith("PASS"),result.Last());
        Note(result.Last());
    }

    // Build and BuildAndTest are the only SDK actions used here.
    // Do not supply -quit for these asynchronous entry points.
    public static void BuildLocal() => RunLocal(false);
    public static void TestLocal() => RunLocal(true);

    static async void RunLocal(bool test)
    {
        if (!Application.isBatchMode) return;
        Directory.CreateDirectory(Out);
        int status = 1;
        string testPath = null, temporaryGuid = null;
        try
        {
            var go = Open();
            if (test)
            {
                // The SDK needs a single regular scene for validation. Use a newly
                // created temporary copy because BuildAndTest can assign a test ID.
                testPath = AssetDatabase.GenerateUniqueAssetPath("Assets/AonaTemporaryTest.unity");
                Check(!File.Exists(testPath) && AssetDatabase.CopyAsset(Local,testPath), "Cannot create test copy");
                temporaryGuid = AssetDatabase.AssetPathToGUID(testPath);
                Check(!string.IsNullOrEmpty(temporaryGuid),"Temporary scene was not registered");
                var scene = EditorSceneManager.OpenScene(testPath);
                go = scene.GetRootGameObjects().Single(x => x.GetComponent<VRCAvatarDescriptor>());
                Check(string.IsNullOrEmpty(go.GetComponent<VRC.Core.PipelineManager>().blueprintId),
                      "Test copy must be unlinked");
                // Label this temporary scene instance only, never the asset or source prefab.
                go.name = "Aona Standard 1.0.4";
            }
            Check(EditorApplication.ExecuteMenuItem("VRChat SDK/Show Control Panel"), "SDK unavailable");
            IVRCSdkAvatarBuilderApi builder = null;
            for (int i=0; i<50; i++)
            {
                await Task.Delay(350);
                if (Resources.FindObjectsOfTypeAll<VRCSdkControlPanel>().Length != 0 &&
                    VRCSdkControlPanel.TryGetBuilder<IVRCSdkAvatarBuilderApi>(out builder)) break;
            }
            Check(builder != null, "SDK startup timeout");
            if (test)
            {
                bool success = false;
                void OnBuilt(object sender,string path) { success = !string.IsNullOrEmpty(path); }
                builder.OnSdkBuildSuccess += OnBuilt;
                try
                {
                    var operation = builder.BuildAndTest(go);
                    Check(await Task.WhenAny(operation,Task.Delay(180000)) == operation,"SDK test timeout");
                    await operation;
                    Check(success,"Missing test build success callback");
                }
                finally { builder.OnSdkBuildSuccess -= OnBuilt; }
            }
            else
            {
                var task = builder.Build(go);
                Check(await Task.WhenAny(task, Task.Delay(180000)) == task,"SDK build timeout");
                var path = await task;
                Check(File.Exists(path) && new FileInfo(path).Length > 10000,"Missing SDK output");
                Directory.CreateDirectory("Logs/Aona");
                File.Copy(path, "Logs/Aona/Aona-Local-" + DateTime.UtcNow.ToString("yyyyMMdd-HHmmss") + ".vrca");
                Note("SDK LOCAL BUILD PASS, bytes=" + new FileInfo(path).Length);
            }
            status = 0;
        }
        catch (Exception e)
        {
            Debug.LogException(e);
            Note("SDK LOCAL " + (test ? "TEST" : "BUILD") + " FAILED: " + e.GetBaseException().GetType().Name);
        }
        finally
        {
            if (test && !string.IsNullOrEmpty(temporaryGuid))
            {
                // Only remove the copy made by this execution. Open verifies the
                // original is still unlinked; never modify a source credential.
                try
                {
                    Open();
                    Check(AssetDatabase.AssetPathToGUID(testPath) == temporaryGuid &&
                          AssetDatabase.DeleteAsset(testPath), "Test copy cleanup failed");
                    if (status == 0)
                        Note("SDK LOCAL TEST PASS, BuildAndTest completed, success callback received, source unlinked");
                }
                catch (Exception e)
                {
                    status = 1;
                    Debug.LogException(e);
                    Note("SDK LOCAL TEST CLEANUP FAILED");
                }
            }
        }
        EditorApplication.Exit(status);
    }
}
#endif
