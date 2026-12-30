#if UNITY_EDITOR
using System;
using System.Globalization;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3.Dynamics.PhysBone.Components;
using Object = UnityEngine.Object;
using static System.FormattableString;

// GPU batch: -batchmode -quit -executeMethod AonaCoatReplay.Run
// Edit Mode replay of Play Mode samples. Never advances or calls the solver.
public static class AonaCoatReplay
{
    const string Folder = "Proof/coat104/";
    const string Output = Folder + "replay/";
    const int Frames = 480, W = 640, H = 620;
    const float Boundary = .69f; // As in check_coat.py, in the neutral T-pose.
    const string Header = "frame,unity_frame,dt_s,phase,panel,root_dx_m,root_dy_m,root_dz_m,yaw_deg,left_deg,right_deg,q1x,q1y,q1z,q1w,q2x,q2y,q2z,q2w,angle1_deg,angle2_deg,tip_dx_mm,tip_dy_mm,tip_dz_mm,tip_mm";

    static void Require(bool ok, string reason)
    {
        if (!ok) throw new InvalidOperationException("Coat replay: " + reason);
    }

    sealed class Row
    {
        public readonly string[] fields;
        public Row(string line)
        {
            fields = line.Split(',');
            Require(fields.Length == 25, "CSV column count");
        }
        public float F(int i)
        {
            float v = float.Parse(fields[i], CultureInfo.InvariantCulture);
            Require(!float.IsInfinity(v) && !float.IsNaN(v), "invalid sample");
            return v;
        }
        public Vector3 V(int i) => new Vector3(F(i), F(i+1), F(i+2));
        public Quaternion Q(int i)
        {
            Quaternion q = new Quaternion(F(i), F(i+1), F(i+2), F(i+3));
            Require(Mathf.Abs(Quaternion.Dot(q,q)-1) < .00001f, "invalid rotation");
            return q.normalized;
        }
    }

    sealed class Chain
    {
        public readonly Transform a, b;
        readonly Quaternion qa, qb;
        readonly Vector3 endpoint;
        public Chain(Transform t)
        {
            a = t;
            b = t.GetChild(0);
            qa = a.localRotation;
            qb = b.localRotation;
            endpoint = t.GetComponent<VRCPhysBone>().endpointPosition;
        }
        public Vector3 Rest()
        {
            a.localRotation = qa;
            b.localRotation = qb;
            return b.TransformPoint(endpoint);
        }
        public float Apply(Row row, Transform root, Vector3 neutral)
        {
            // Absolute local quaternions in the original FBX axes, not Euler deltas.
            a.localRotation = row.Q(11);
            b.localRotation = row.Q(15);
            Vector3 actual = Quaternion.Inverse(root.rotation) *
                (b.TransformPoint(endpoint) - neutral) * 1000;
            return Vector3.Distance(actual, row.V(21));
        }
    }

    // Still captures use the exact CPU-baked vertices measured for the CSV.
    // This avoids reuse of a previous GPU skinning buffer within one editor tick.
    sealed class Surface : IDisposable
    {
        readonly SkinnedMeshRenderer skin;
        readonly GameObject copy;
        public readonly Mesh mesh = new Mesh();
        public Surface(GameObject go, string name)
        {
            skin = go.GetComponentsInChildren<SkinnedMeshRenderer>().Single(x => x.name == name);
            copy = new GameObject("Replay " + name) { layer = 30 };
            copy.AddComponent<MeshFilter>().sharedMesh = mesh;
            copy.AddComponent<MeshRenderer>().sharedMaterials = skin.sharedMaterials;
            Require(skin.gameObject.layer != 30 && skin.enabled, "unexpected renderer " + name);
        }
        public void Bake()
        {
            skin.BakeMesh(mesh, true);
            mesh.RecalculateBounds();
            copy.transform.SetPositionAndRotation(skin.transform.position, skin.transform.rotation);
            // BakeMesh(true) already includes the renderer scale.
        }
        public void Topology(BinaryWriter stream)
        {
            int[] indices = mesh.triangles;
            stream.Write(mesh.vertexCount);
            stream.Write(indices.Length/3);
            foreach (int index in indices) stream.Write(index);
        }
        public void Points(BinaryWriter stream, Vector3[] vertices)
        {
            Matrix4x4 world = copy.transform.localToWorldMatrix;
            foreach (Vector3 v in vertices)
            {
                Vector3 p = world.MultiplyPoint3x4(v);
                stream.Write(p.x);
                stream.Write(p.y);
                stream.Write(p.z);
            }
        }
        public bool[] LowerMask(Transform root)
        {
            Bake();
            return mesh.vertices.Select(v =>
                root.InverseTransformPoint(copy.transform.TransformPoint(v)).y < Boundary).ToArray();
        }
        public void Dispose()
        {
            Object.DestroyImmediate(copy);
            Object.DestroyImmediate(mesh);
        }
    }

    sealed class View : IDisposable
    {
        readonly Camera cam;
        readonly RenderTexture rt;
        readonly Texture2D pair = new Texture2D(2*W,H,TextureFormat.RGB24,false);
        public View(Quaternion rest)
        {
            cam = new GameObject("Replay camera").AddComponent<Camera>();
            cam.enabled = false;
            cam.orthographic = true;
            cam.orthographicSize = .336f;
            cam.aspect = (float)W/H;
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(.80f,.865f,.919f);
            cam.nearClipPlane = .1f;
            cam.farClipPlane = 8;
            cam.allowHDR = false;
            cam.cullingMask = 1 << 30;
            cam.transform.rotation = rest * Quaternion.Euler(3,52.5f,0);
            rt = RenderTexture.GetTemporary(W,H,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB,4);
            cam.targetTexture = rt;
        }
        public void Capture(Vector3 position, int column, int frame)
        {
            // Compensate translation only. The same fixed axes show the full 105-degree turn.
            cam.transform.position = position + Vector3.up*.696f - cam.transform.forward*3;
            RenderTexture old = RenderTexture.active;
            try
            {
                cam.Render();
                RenderTexture.active = rt;
                pair.ReadPixels(new Rect(0,0,W,H),column*W,0,false);
            }
            finally { RenderTexture.active = old; }
            if (column == 1)
            {
                pair.Apply(false,false);
                File.WriteAllBytes(Output + Invariant($"replay-{frame/3:000}.png"),pair.EncodeToPNG());
            }
        }
        public void Dispose()
        {
            cam.targetTexture = null;
            RenderTexture.ReleaseTemporary(rt);
            Object.DestroyImmediate(pair);
            Object.DestroyImmediate(cam.gameObject);
        }
    }

    static void Relax(Animator animator, bool left)
    {
        var up = animator.GetBoneTransform(left ? HumanBodyBones.LeftUpperArm : HumanBodyBones.RightUpperArm);
        var low = animator.GetBoneTransform(left ? HumanBodyBones.LeftLowerArm : HumanBodyBones.RightLowerArm);
        var wrist = animator.GetBoneTransform(left ? HumanBodyBones.LeftHand : HumanBodyBones.RightHand);
        Vector3 d = animator.transform.rotation * new Vector3(left ? -.20f : .20f,-1,.04f);
        up.rotation = Quaternion.FromToRotation(low.position-up.position,d)*up.rotation;
        d += animator.transform.forward*.32f;
        low.rotation = Quaternion.FromToRotation(wrist.position-low.position,d)*low.rotation;
    }

    public static void Run()
    {
        Require(Application.isBatchMode && !EditorApplication.isPlayingOrWillChangePlaymode,
            "dedicated Edit Mode batch required");
        Directory.CreateDirectory(Output);
        File.WriteAllText(Folder+"replay.txt","PENDING\n");
        try { Replay(); }
        catch (Exception e)
        {
            if (File.ReadLines(Folder+"replay.txt").First()=="PENDING")
                File.WriteAllText(Folder+"replay.txt","FAIL\n"+e.GetType().Name+"\n");
            throw;
        }
    }

    static void Replay()
    {
        Require(File.ReadLines(Folder+"play.txt").First() == "PASS","Play Mode probe did not pass");
        string[] lines = File.ReadAllLines(Folder+"play.csv");
        Require(lines.Length == Frames*4+1 && lines[0] == Header,"CSV format or sample count");
        var scene = EditorSceneManager.OpenScene("Assets/Xenoah_PC_Ready/Run/Xenoah_LocalTest.unity");
        var go = scene.GetRootGameObjects().Single(x => x.GetComponent<VRCAvatarDescriptor>());
        var pm = go.GetComponent<VRC.Core.PipelineManager>();
        Require(pm && string.IsNullOrEmpty(pm.blueprintId),"unlinked LocalTest required");
        AonaCoatDynamics.Validate(go);
        var root = go.transform;
        Vector3 origin = root.position;
        Quaternion rest = root.rotation;
        var animator = go.GetComponent<Animator>();
        var left = animator.GetBoneTransform(HumanBodyBones.LeftUpperLeg);
        var right = animator.GetBoneTransform(HumanBodyBones.RightUpperLeg);
        Quaternion leftRest = left.localRotation, rightRest = right.localRotation;
        var chains = go.GetComponentsInChildren<VRCPhysBone>()
            .Where(p => p.transform.parent == left || p.transform.parent == right)
            .Where(p => p.name.EndsWith("CoatFront1") || p.name.EndsWith("CoatBack1"))
            .Select(p => new Chain(p.transform)).ToArray();
        Require(chains.Length == 4, "expected four thigh chains");
        using (var coat = new Surface(go,"Coat"))
        using (var body = new Surface(go,"Body"))
        using (var view = new View(rest))
        using (var binary = new BinaryWriter(new FileStream(Folder+"surfaces.bin",FileMode.Create,FileAccess.Write,FileShare.None,262144)))
        using (var csv = new StreamWriter(Folder+"replay.csv",false))
        {
            bool[] lower = coat.LowerMask(root);
            int count = lower.Count(x => x);
            Require(count > 50 && count < lower.Length,"hem mask");
            // Local QA only. Little endian ACS1, int32 frame count, then two
            // blocks (Body, Coat): int32 vertex count, triangle count, indices.
            // Each frame: int32 n, then float32 XYZ in world metres for
            // Body, Coat at rest, Coat with the measured rotations.
            binary.Write(System.Text.Encoding.ASCII.GetBytes("ACS1"));
            binary.Write(Frames);
            body.Bake();
            body.Topology(binary);
            coat.Topology(binary);
            Relax(animator,true);
            Relax(animator,false);
            float upperMax=0, tipError=0, minPeak=float.MaxValue, peak=0, final=0, tail=0;
            int peakFrame=-1, images=0, firstTick=0;
            csv.WriteLine("frame,phase,png_index,upper_max_mm,hem_min_mm,hem_max_mm,hem_rms_mm,tip_vector_error_max_mm");
            for (int n=0; n<Frames; ++n)
            {
                var rows = lines.Skip(1+4*n).Take(4).Select(x=>new Row(x)).ToDictionary(x=>x.fields[4]);
                var pose = rows.Values.First();
                if (n==0) firstTick = (int)pose.F(1);
                foreach (var r in rows.Values)
                    Require(r.F(0)==n && r.F(1)==firstTick+n && Mathf.Abs(r.F(2)-1f/60)<.000002f &&
                        r.fields.Take(4).SequenceEqual(pose.fields.Take(4)) &&
                        r.fields.Skip(5).Take(6).SequenceEqual(pose.fields.Skip(5).Take(6)),
                        "inconsistent pose or timing at "+n);

                root.SetPositionAndRotation(origin+pose.V(5),rest*Quaternion.Euler(0,pose.F(8),0));
                left.rotation = Quaternion.AngleAxis(pose.F(9),root.right)*left.parent.rotation*leftRest;
                right.rotation = Quaternion.AngleAxis(pose.F(10),root.right)*right.parent.rotation*rightRest;
                Vector3[] tips = chains.Select(c=>c.Rest()).ToArray();
                coat.Bake();
                Vector3[] reference = coat.mesh.vertices;
                bool capture = n%3==0;
                body.Bake();
                binary.Write(n);
                body.Points(binary,body.mesh.vertices);
                coat.Points(binary,reference);
                if (capture)
                {
                    view.Capture(root.position,0,n);
                }
                float error = 0;
                for (int i=0; i<chains.Length; ++i)
                    error = Mathf.Max(error,chains[i].Apply(rows[chains[i].a.name],root,tips[i]));
                coat.Bake();
                Vector3[] moved = coat.mesh.vertices;
                coat.Points(binary,moved);
                Require(reference.Length==lower.Length && moved.Length==lower.Length,"mesh changed");
                if (capture)
                {
                    view.Capture(root.position,1,n);
                    ++images;
                }
                float upper=0, lo=float.MaxValue, hi=0;
                double squares=0;
                for (int i=0; i<lower.Length; ++i)
                {
                    float d = 1000*Vector3.Distance(moved[i],reference[i]);
                    if (!lower[i]) upper=Mathf.Max(upper,d);
                    else
                    {
                        lo=Mathf.Min(lo,d);
                        hi=Mathf.Max(hi,d);
                        squares+=(double)d*d;
                    }
                }
                double rms = Math.Sqrt(squares/count);
                Require(!double.IsNaN(rms+upper+error) && !double.IsInfinity(rms+upper+error),"invalid mesh");
                upperMax=Mathf.Max(upperMax,upper);
                tipError=Mathf.Max(tipError,error);
                minPeak=Mathf.Min(minPeak,hi);
                if (hi>peak) { peak=hi; peakFrame=n; }
                if (n>=Frames-30) tail=Mathf.Max(tail,hi);
                final=hi;
                string index=capture ? (n/3).ToString("000",CultureInfo.InvariantCulture) : "";
                csv.WriteLine(Invariant($"{n},{pose.fields[3]},{index},{upper:F6},{lo:F6},{hi:F6},{rms:F6},{error:F6}"));
            }
            bool pass = images==160 && upperMax<.01f && tipError<.05f && peak>.05f && final<.5f;
            string report = (pass ? "PASS\n" : "FAIL\n") +
                "Unity Edit Mode BakeMesh(true) / measured Play Mode local rotations relative to thighs\n" +
                "480 poses at 60 Hz / 160 paired captures at 20 fps / left rest, right measured\n" +
                "Translation tracked, fixed orthographic axes, arms relaxed equally for both poses.\n" +
                Invariant($"Neutral hem y < {Boundary:F3} m: {count} vertices; upper: {lower.Length-count}\n") +
                Invariant($"upper_max_mm={upperMax:F6} tip_vector_error_max_mm={tipError:F6}\n") +
                Invariant($"hem_frame_peak_min_mm={minPeak:F6} hem_max_mm={peak:F6} peak_frame={peakFrame}\n") +
                Invariant($"last_30_max_mm={tail:F6} final_max_mm={final:F6}\n") +
                "Checks in mm: upper < 0.01, tip error < 0.05, peak > 0.05, final < 0.5\n";
            File.WriteAllText(Folder+"replay.txt",report);
            Debug.Log("[AonaCoatReplay] "+report);
            Require(pass,"replay checks failed");
        }
    }
}
#endif
