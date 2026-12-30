#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.Linq;
using UnityEditor;
using UnityEngine;
using VRC.Dynamics;
using VRC.SDK3.Dynamics.PhysBone.Components;
using PB = VRC.Dynamics.VRCPhysBoneBase;

// Editor-only. Configure after copying the FBX rest transforms into the open prefab.
public static class AonaCoatDynamics
{
    public const float Limit = 6f;
    const float Pull = .39f, Spring = .52f, Stiffness = .27f, Immobile = .77f;

    static void Require(bool condition, string error)
    {
        if (!condition) throw new InvalidOperationException("Coat: " + error);
    }

    static Transform[] Chains(GameObject root)
    {
        var nodes = root.GetComponentsInChildren<Transform>(true);
        var result = new List<Transform>(4);
        foreach (string side in new[] { "Left", "Right" })
        foreach (string panel in new[] { "Front", "Back" })
        {
            string prefix = side + "Coat" + panel;
            var a = nodes.Single(x => x.name == prefix + "1");
            var b = nodes.Single(x => x.name == prefix + "2");
            Require(a.parent == nodes.Single(x => x.name == side + "UpperLeg") &&
                    a.childCount == 1 && b.parent == a && b.childCount == 0,
                    "unexpected chain " + prefix);
            float length = root.transform.InverseTransformVector(b.position - a.position).magnitude;
            Require(length > .04f && length < .12f, "check rest length " + prefix);
            Require(a.GetComponents<PB>().Length <= 1 && !b.GetComponent<PB>(),
                    "multiple solvers " + prefix);
            result.Add(a);
        }
        // Do not adopt an unrelated component or let another solver drive these joints.
        foreach (var pb in root.GetComponentsInChildren<PB>(true))
        {
            var anchor = pb.rootTransform ? pb.rootTransform : pb.transform;
            bool own = result.Contains(pb.transform);
            Require(own ? pb is VRCPhysBone && anchor == pb.transform :
                    result.All(a => !a.IsChildOf(anchor) && !anchor.IsChildOf(a)),
                    "overlapping solver " + pb.name);
        }
        return result.ToArray();
    }

    // Extend the second joint by one measured segment in its own imported FBX axes.
    static Vector3 Endpoint(Transform a)
    {
        var b = a.GetChild(0);
        return b.InverseTransformVector(b.position - a.position);
    }

    static AnimationCurve[] Curves(PB p) => new[] {
        p.pullCurve, p.springCurve, p.stiffnessCurve, p.gravityCurve, p.gravityFalloffCurve,
        p.immobileCurve, p.radiusCurve, p.maxAngleXCurve, p.maxAngleZCurve,
        p.limitRotationXCurve, p.limitRotationYCurve, p.limitRotationZCurve,
        p.maxStretchCurve, p.maxSquishCurve, p.stretchMotionCurve
    };

    public static void Configure(GameObject root)
    {
        Require(!Application.isPlaying, "configure at rest only");
        foreach (var a in Chains(root))
        {
            var p = a.GetComponent<VRCPhysBone>();
            if (!p) p = a.gameObject.AddComponent<VRCPhysBone>();
            p.enabled = true;
            p.version = PB.Version.Version_1_1;
            p.integrationType = PB.IntegrationType.Simplified;
            p.rootTransform = a;
            p.ignoreOtherPhysBones = true;
            p.ignoreTransforms = new List<Transform>();
            p.endpointPosition = Endpoint(a);
            p.multiChildType = PB.MultiChildType.Ignore;
            p.pull = Pull;
            p.spring = Spring;
            p.stiffness = Stiffness;
            p.gravity = p.gravityFalloff = 0f;
            p.immobileType = PB.ImmobileType.AllMotion;
            p.immobile = Immobile;
            p.limitType = PB.LimitType.Angle;
            p.maxAngleX = p.maxAngleZ = Limit;
            p.limitRotation = Vector3.zero;
            p.allowCollision = p.allowGrabbing = p.allowPosing = PB.AdvancedBool.False;
            p.colliders = new List<VRCPhysBoneColliderBase>();
            p.radius = p.maxStretch = p.maxSquish = p.stretchMotion = 0f;
            p.snapToHand = p.isAnimated = false;
            p.resetWhenDisabled = true;
            p.parameter = "";
            foreach (var curve in Curves(p))
                if (curve != null && curve.length > 0) curve.keys = Array.Empty<Keyframe>();
            EditorUtility.SetDirty(p);
        }
        Validate(root);
    }

    // Read only. Call on the reloaded, neutral prefab or LocalTest instance.
    public static void Validate(GameObject root)
    {
        foreach (var a in Chains(root))
        {
            var p = a.GetComponent<VRCPhysBone>();
            Require(p && p.enabled && p.rootTransform == a && p.ignoreOtherPhysBones &&
                    p.ignoreTransforms.Count == 0 && p.multiChildType == PB.MultiChildType.Ignore &&
                    (p.endpointPosition - Endpoint(a)).sqrMagnitude < 1e-10f, "root or tip " + a.name);
            Require(p.version == PB.Version.Version_1_1 && p.integrationType == PB.IntegrationType.Simplified &&
                    p.pull == Pull && p.spring == Spring && p.stiffness == Stiffness && p.gravity == 0 &&
                    p.gravityFalloff == 0 && p.immobileType == PB.ImmobileType.AllMotion && p.immobile == Immobile &&
                    p.limitType == PB.LimitType.Angle && p.maxAngleX == Limit && p.maxAngleZ == Limit &&
                    p.limitRotation == Vector3.zero && Curves(p).All(c => c == null || c.length == 0),
                    "motion or limit " + a.name);
            Require(p.allowCollision == PB.AdvancedBool.False && p.allowGrabbing == PB.AdvancedBool.False &&
                    p.allowPosing == PB.AdvancedBool.False && p.colliders.Count == 0 && p.radius == 0 &&
                    p.maxStretch == 0 && p.maxSquish == 0 && p.stretchMotion == 0 && !p.isAnimated &&
                    !p.snapToHand && p.resetWhenDisabled && string.IsNullOrEmpty(p.parameter),
                    "interaction or stretch " + a.name);
        }
    }
}
#endif
