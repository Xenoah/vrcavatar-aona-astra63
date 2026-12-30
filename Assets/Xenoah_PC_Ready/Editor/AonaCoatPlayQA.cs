#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.Dynamics;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3.Dynamics.PhysBone.Components;
using static System.FormattableString;

// Dedicated GPU batch: -batchmode -executeMethod AonaCoatPlayQA.Run (no -quit).
// Play Mode only. No build, upload, scene save or manual calls to the SDK solver.
public static class AonaCoatPlayQA
{
    const string Folder = "Proof/coat104/";
    const string Key = "Aona.CoatPlayQA.";
    const int Hz = 60, Total = 480;
    static Transform root, left, right;
    static Vector3 position;
    static Quaternion rotation, leftRest, rightRest;
    static Panel[] panels;
    static StreamWriter csv;
    static int n, lastFrame, warmup;
    static string phase;
    static float leftPitch, rightPitch, yaw;
    static bool stopped;

    sealed class Panel
    {
        public VRCPhysBone pb;
        public Transform first, second;
        public Quaternion q1, q2;
        public Vector3 tipAtRest;
        public float maxAngle, maxOffset, residual;
        public Panel(VRCPhysBone component)
        {
            pb = component;
            first = pb.rootTransform;
            second = first.GetChild(0);
            q1 = first.localRotation;
            q2 = second.localRotation;
            tipAtRest = first.parent.InverseTransformPoint(second.TransformPoint(pb.endpointPosition));
        }

        static float Delta(Quaternion rest, Quaternion actual)
        {
            Quaternion q = Quaternion.Inverse(rest) * actual;
            return 2 * Mathf.Rad2Deg * Mathf.Atan2(new Vector3(q.x,q.y,q.z).magnitude, Mathf.Abs(q.w));
        }

        public void Sample()
        {
            var a = first.localRotation;
            var b = second.localRotation;
            float da = Delta(q1, a), db = Delta(q2, b);
            // Subtract rigid thigh motion to measure only the relative solver response.
            Vector3 actual = second.TransformPoint(pb.endpointPosition);
            Vector3 d = Quaternion.Inverse(root.rotation) * (actual - first.parent.TransformPoint(tipAtRest)) * 1000;
            Vector3 move = root.position - position;
            if (float.IsNaN(d.magnitude + da + db) || float.IsInfinity(d.magnitude + da + db))
                throw new Exception("Invalid sample: " + pb.name);
            maxAngle = Mathf.Max(maxAngle, Mathf.Max(da,db));
            maxOffset = Mathf.Max(maxOffset, d.magnitude);
            residual = d.magnitude;
            csv.WriteLine(Invariant($"{n},{Time.frameCount},{Time.deltaTime:F6},{phase},{pb.name},{move.x:F6},{move.y:F6},{move.z:F6},{yaw:F4},{leftPitch:F4},{rightPitch:F4},{a.x:F7},{a.y:F7},{a.z:F7},{a.w:F7},{b.x:F7},{b.y:F7},{b.z:F7},{b.w:F7},{da:F5},{db:F5},{d.x:F5},{d.y:F5},{d.z:F5},{residual:F5}"));
        }
    }

    static GameObject Avatar() => UnityEngine.SceneManagement.SceneManager.GetActiveScene()
        .GetRootGameObjects().Single(x => x.GetComponent<VRCAvatarDescriptor>());

    public static void Run()
    {
        if (!Application.isBatchMode || EditorApplication.isPlayingOrWillChangePlaymode)
            throw new InvalidOperationException("Dedicated Edit Mode batch required");
        Directory.CreateDirectory(Folder);
        EditorSceneManager.OpenScene("Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity");
        var go = Avatar();
        var pipeline = go.GetComponent<VRC.Core.PipelineManager>();
        if (!pipeline || !string.IsNullOrEmpty(pipeline.blueprintId))
            throw new InvalidOperationException("Unlinked LocalTest required");
        AonaCoatDynamics.Validate(go);
        File.WriteAllText(Folder + "play.txt", "PENDING\n");
        SessionState.SetInt(Key + "status", -1);
        SessionState.SetFloat(Key + "deadline", (float)EditorApplication.timeSinceStartup + 150f);
        SessionState.SetBool(Key + "active", true);
        Install();
        EditorApplication.EnterPlaymode();
    }

    [InitializeOnLoadMethod]
    static void Install()
    {
        if (!SessionState.GetBool(Key + "active", false)) return;
        EditorApplication.playModeStateChanged -= Changed;
        EditorApplication.playModeStateChanged += Changed;
        EditorApplication.update -= Watch;
        EditorApplication.update += Watch;
    }

    static void Watch()
    {
        int status = SessionState.GetInt(Key + "status", -1);
        if (status >= 0 && !EditorApplication.isPlayingOrWillChangePlaymode) { Exit(status); return; }
        if (EditorApplication.timeSinceStartup <= SessionState.GetFloat(Key + "deadline", 0)) return;
        if (status >= 0) { Exit(2); return; }
        Finish(false, "Timed out waiting for SDK callbacks");
    }

    static void Changed(PlayModeStateChange change)
    {
        if (change == PlayModeStateChange.EnteredEditMode)
        {
            int status = SessionState.GetInt(Key + "status", -1);
            if (status < 0) File.WriteAllText(Folder + "play.txt", "FAIL: unexpected Play Mode exit\n");
            Exit(status < 0 ? 1 : status);
            return;
        }
        if (change != PlayModeStateChange.EnteredPlayMode) return;
        try
        {
            var go = Avatar();
            root = go.transform;
            var animator = go.GetComponent<Animator>();
            animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
            left = animator.GetBoneTransform(HumanBodyBones.LeftUpperLeg);
            right = animator.GetBoneTransform(HumanBodyBones.RightUpperLeg);
            position = root.position; rotation = root.rotation;
            leftRest = left.localRotation; rightRest = right.localRotation;
            panels = go.GetComponentsInChildren<VRCPhysBone>()
                .Where(p => p.transform.parent == left || p.transform.parent == right)
                .Where(p => p.name.EndsWith("CoatFront1") || p.name.EndsWith("CoatBack1"))
                .OrderBy(p => p.name, StringComparer.Ordinal).Select(p => new Panel(p)).ToArray();
            if (panels.Length != 4) throw new Exception("Expected four enabled coat chains");
            csv = new StreamWriter(Folder + "play.csv", false);
            csv.WriteLine("frame,unity_frame,dt_s,phase,panel,root_dx_m,root_dy_m,root_dz_m,yaw_deg,left_deg,right_deg,q1x,q1y,q1z,q1w,q2x,q2y,q2z,q2w,angle1_deg,angle2_deg,tip_dx_mm,tip_dy_mm,tip_dz_mm,tip_mm");
            Time.captureFramerate = Hz;
            lastFrame = -1; warmup = 0; n = -1;
            VRCDynamicsScheduler.OnFrameCompleteLate += Complete;
        }
        catch (Exception e) { Finish(false, e.Message); }
    }

    // Supply trunk and thigh motion for the NEXT tick. No writes to any coat transform.
    static void Drive()
    {
        float t = n / (float)Hz;
        float stride = Mathf.Clamp01(Mathf.Min(t, 2.5f - t) * 3);
        float step = t * 2 * Mathf.PI;
        float z = Mathf.Clamp(t, 0, 2.5f) * 1.1f;
        float y = .012f * stride * Mathf.Sin(2 * step);
        float jump = Mathf.Clamp01(t - 3.5f);
        float lift = jump >= 1 ? 0 : Mathf.Sin(Mathf.PI * jump);
        y += .23f * lift;
        yaw = Mathf.SmoothStep(0, 105, (t - 4.5f) / 1.5f);
        leftPitch = 23 * stride * Mathf.Sin(step) - 18 * lift;
        rightPitch = -23 * stride * Mathf.Sin(step) - 18 * lift;
        phase = n < 150 ? "walk" : n < 210 ? "stop" : n < 270 ? "jump" : n < 360 ? "turn" : "settle";
        root.SetPositionAndRotation(position + rotation * new Vector3(0, y, z),
            rotation * Quaternion.Euler(0, yaw, 0));
        left.rotation = Quaternion.AngleAxis(leftPitch, root.right) * left.parent.rotation * leftRest;
        right.rotation = Quaternion.AngleAxis(rightPitch, root.right) * right.parent.rotation * rightRest;
    }

    static void Complete()
    {
        if (stopped || Time.frameCount == lastFrame) return;
        try
        {
            if (n >= 0 && Time.frameCount != lastFrame + 1) throw new Exception("Missing solver frame");
            lastFrame = Time.frameCount;
            if (warmup++ < 30) return;
            if (!PhysBoneManager.Inst || panels.Any(p => !PhysBoneManager.Inst.HasPhysBone(p.pb)))
                throw new Exception("SDK manager did not register all panels");
            if (n >= 0) foreach (var p in panels) p.Sample();
            if (++n < Total) { Drive(); return; }
            bool pass = panels.All(p => p.maxOffset > .05f && p.maxAngle <= AonaCoatDynamics.Limit + .25f && p.residual < .5f);
            Finish(pass, "SDK Play Mode / 480 frames / 60 Hz / relative to thigh\n" +
                string.Join("\n", panels.Select(p => Invariant($"{p.pb.name}: peak_deg={p.maxAngle:F4} peak_mm={p.maxOffset:F4} final_mm={p.residual:F4}"))));
        }
        catch (Exception e) { Finish(false, e.Message); }
    }

    static void Finish(bool pass, string details)
    {
        if (stopped) return;
        stopped = true;
        VRCDynamicsScheduler.OnFrameCompleteLate -= Complete;
        SessionState.SetInt(Key + "status", pass ? 0 : 1);
        SessionState.SetFloat(Key + "deadline", (float)EditorApplication.timeSinceStartup + 25f);
        try
        {
            csv?.Dispose();
            File.WriteAllText(Folder + "play.txt", (pass ? "PASS\n" : "FAIL\n") + details + "\n");
            Debug.Log("[AonaCoatPlayQA] " + details);
        }
        catch (Exception e) { SessionState.SetInt(Key + "status", 1); Debug.LogException(e); }
        finally
        {
            EditorApplication.delayCall += () =>
            {
                if (EditorApplication.isPlaying) EditorApplication.ExitPlaymode();
                else Exit(1);
            };
        }
    }

    static void Exit(int code)
    {
        SessionState.SetBool(Key + "active", false);
        EditorApplication.update -= Watch;
        EditorApplication.playModeStateChanged -= Changed;
        EditorApplication.Exit(code);
    }
}
#endif
