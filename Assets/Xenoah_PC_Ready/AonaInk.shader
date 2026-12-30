Shader "Aona/Ink"
{
    Properties
    {
        _MainTex ("Palette (sRGB)", 2D) = "white" {}
        _Line ("Outline (m)", Range (0, 0.003)) = 0.00125
        _Ink ("Outline color", Color) = (0.036,0.087,0.145,1)
        _Shade ("Shadow depth", Range (0, 1)) = 0.43
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" "VRCFallback"="Unlit" "DisableBatching"="True" }

        CGINCLUDE
        #include "UnityCG.cginc"
        struct InputData
        {
            float4 vertex : POSITION;
            float3 normal : NORMAL;
            float2 uv : TEXCOORD0;
            UNITY_VERTEX_INPUT_INSTANCE_ID
        };
        struct Varyings
        {
            float4 pos : SV_POSITION;
            float3 normal : TEXCOORD0;
            float2 uv : TEXCOORD1;
            UNITY_VERTEX_OUTPUT_STEREO
        };
        sampler2D _MainTex;
        float4 _MainTex_ST;
        half4 _Ink;
        half _Shade;
        float _Line;

        Varyings Draw(InputData v, float offset)
        {
            Varyings o;
            UNITY_SETUP_INSTANCE_ID(v);
            UNITY_INITIALIZE_OUTPUT(Varyings, o);
            UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
            o.uv = TRANSFORM_TEX(v.uv, _MainTex);
            o.normal = UnityObjectToWorldNormal(v.normal);
            float3 world = mul(unity_ObjectToWorld, v.vertex).xyz;
            // Constant world-space stroke for skinned geometry. Keep each eye's own projection.
            o.pos = UnityWorldToClipPos(world + offset * o.normal);
            return o;
        }
        Varyings SurfaceVert(InputData v) { return Draw(v, 0.0); }
        Varyings StrokeVert(InputData v) { return Draw(v, _Line); }

        half4 Surface(Varyings i, fixed facing : VFACE) : SV_Target
        {
            half3 pigment = tex2D(_MainTex, i.uv).rgb;
            half3 n = normalize(i.normal) * (facing < 0 ? -1 : 1);
            // A broad key above the camera retains palette hues in dark VR worlds.
            half3 viewN = mul((float3x3)UNITY_MATRIX_V, n);
            half light = dot(viewN, half3(-0.37, 0.74, 0.562));
            half shadow = 1.0 - smoothstep(-0.16, 0.035, light);
            // Keep the line work and mouth details on warm face swatches legible.
            half warm = smoothstep(0.018, 0.095, pigment.r - pigment.g);
            shadow *= 1.0 - 0.83 * warm;
            half grad = 0.1 * saturate(0.72 - light);
            half3 multiplier = 1 - _Shade * ((shadow * half3(0.96,0.77,0.54)) + grad);
            return half4(pigment * multiplier, 1);
        }
        half4 Stroke(Varyings i) : SV_Target
        {
            clip(_Line - 0.00001);
            return _Ink;
        }
        ENDCG

        Pass
        {
            Name "PALETTE"
            Cull Off
            ZWrite On
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex SurfaceVert
            #pragma fragment Surface
            #pragma multi_compile_instancing
            ENDCG
        }
        Pass
        {
            Name "STROKE"
            Cull Front
            ZWrite On
            Offset 1, 1
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex StrokeVert
            #pragma fragment Stroke
            #pragma multi_compile_instancing
            ENDCG
        }
        UsePass "Legacy Shaders/VertexLit/SHADOWCASTER"
    }
    Fallback "Unlit/Texture"
}
