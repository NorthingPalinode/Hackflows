Shader "QingdaoDoorHouse/URP_PersonCutout"
{
    Properties
    {
        _MainTex ("Camera Feed", 2D) = "black" {}
        _MaskTex ("Person Mask (R8)", 2D) = "white" {}
        _MirrorX ("Mirror Horizontal", Range(0, 1)) = 1
        _FlipY ("Flip Color Y", Range(0, 1)) = 0
        _FlipMaskY ("Flip Mask Y", Range(0, 1)) = 0
        _MaskThreshold ("Mask Threshold", Range(0.0, 1.0)) = 0.54
        _EdgeFeather ("Edge Feather", Range(0.001, 0.5)) = 0.065
        _ColorGuideStrength ("Color Guide Strength", Range(0.0, 80.0)) = 28.0
        _MaskShrink ("Mask Shrink", Range(0.0, 2.0)) = 0.65
        _EdgeDespill ("Edge Despill", Range(0.0, 1.0)) = 0.80
        _WarmTint ("Warm Tint", Color) = (1.0, 0.955, 0.895, 1.0)
        _WarmStrength ("Warm Tint Strength", Range(0.0, 1.0)) = 0.10
        _DebugMaskOnly ("Debug Mask Only", Range(0, 1)) = 0
    }

    SubShader
    {
        Tags
        {
            "RenderPipeline" = "UniversalPipeline"
            "Queue" = "Transparent"
            "RenderType" = "Transparent"
            "IgnoreProjector" = "True"
        }

        Pass
        {
            Name "PersonCutoutPass"
            Tags { "LightMode" = "UniversalForward" }

            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Off

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float2 uv : TEXCOORD0;
            };

            struct Varyings
            {
                float4 positionHCS : SV_POSITION;
                float2 uv : TEXCOORD0;
            };

            TEXTURE2D(_MainTex);
            SAMPLER(sampler_MainTex);
            float4 _MainTex_TexelSize;

            TEXTURE2D(_MaskTex);
            SAMPLER(sampler_MaskTex);
            float4 _MaskTex_TexelSize;

            CBUFFER_START(UnityPerMaterial)
                float4 _MainTex_ST;
                float4 _MaskTex_ST;
                half4 _WarmTint;
                half _MirrorX;
                half _FlipY;
                half _FlipMaskY;
                half _MaskThreshold;
                half _EdgeFeather;
                half _ColorGuideStrength;
                half _MaskShrink;
                half _EdgeDespill;
                half _WarmStrength;
                half _DebugMaskOnly;
            CBUFFER_END

            Varyings vert(Attributes IN)
            {
                Varyings OUT;
                OUT.positionHCS = TransformObjectToHClip(IN.positionOS.xyz);
                OUT.uv = IN.uv;
                return OUT;
            }

            // 3x3 (9-tap) joint-bilateral color-guided mask refinement:
            // Snaps the 256x256 segmentation mask tightly to full-res camera edges (hair, glasses, collars).
            half SampleColorGuidedMask(
                float2 colorUV,
                float2 maskUV,
                half3 centerColor,
                float xDir,
                float colorYDir,
                float maskYDir)
            {
                float2 stepUV = _MaskTex_TexelSize.xy * 1.15;
                half guideStrength = max(_ColorGuideStrength, 0.0h);

                half maskSum = 0.0h;
                half weightSum = 0.0h;

                [unroll]
                for (int iy = -1; iy <= 1; iy++)
                {
                    [unroll]
                    for (int ix = -1; ix <= 1; ix++)
                    {
                        float2 offsetScreen = float2((float)ix, (float)iy) * stepUV;
                        float2 cUV = saturate(colorUV + float2(offsetScreen.x * xDir, offsetScreen.y * colorYDir));
                        float2 mUV = saturate(maskUV + float2(offsetScreen.x * xDir, offsetScreen.y * maskYDir));

                        half3 nbrColor = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, cUV).rgb;
                        half nbrMask = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, mUV).r;

                        half3 diff = nbrColor - centerColor;
                        half distSq = dot(diff, diff);
                        half colorWeight = exp(-distSq * guideStrength);

                        half spatialWeight = (ix == 0 && iy == 0)
                            ? 1.0h
                            : ((ix == 0 || iy == 0) ? 0.65h : 0.45h);

                        half w = spatialWeight * colorWeight;
                        maskSum += nbrMask * w;
                        weightSum += w;
                    }
                }

                half guidedMask = maskSum / max(weightSum, 1e-4h);

                // Subtle inward shrink to trim outermost semi-transparent halo pixels
                if (_MaskShrink > 0.001h)
                {
                    float2 shrinkStep = _MaskTex_TexelSize.xy * (_MaskShrink * 0.70);
                    half mL = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(-shrinkStep.x * xDir, 0.0))).r;
                    half mR = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2( shrinkStep.x * xDir, 0.0))).r;
                    half mD = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(0.0, -shrinkStep.y * maskYDir))).r;
                    half mU = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(0.0,  shrinkStep.y * maskYDir))).r;
                    half minNbr = min(min(mL, mR), min(mD, mU));
                    half eroded = min(guidedMask, minNbr);
                    guidedMask = lerp(guidedMask, eroded, saturate(_MaskShrink * 0.55h));
                }

                return guidedMask;
            }

            half4 frag(Varyings IN) : SV_Target
            {
                float2 baseUV = IN.uv;
                float mirroredX = lerp(baseUV.x, 1.0 - baseUV.x, _MirrorX);

                float2 colorUV = float2(mirroredX, lerp(baseUV.y, 1.0 - baseUV.y, _FlipY));
                colorUV = colorUV * _MainTex_ST.xy + _MainTex_ST.zw;

                float2 maskUV = float2(mirroredX, lerp(baseUV.y, 1.0 - baseUV.y, _FlipMaskY));
                maskUV = maskUV * _MaskTex_ST.xy + _MaskTex_ST.zw;

                float xDir = lerp(1.0, -1.0, _MirrorX);
                float colorYDir = lerp(1.0, -1.0, _FlipY);
                float maskYDir = lerp(1.0, -1.0, _FlipMaskY);

                half4 camColor = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, colorUV);
                half maskSample = SampleColorGuidedMask(colorUV, maskUV, camColor.rgb, xDir, colorYDir, maskYDir);

                half feather = max(_EdgeFeather, 0.001h);
                half low = saturate(_MaskThreshold - feather);
                half high = max(saturate(_MaskThreshold + feather), low + 0.001h);
                half alpha = smoothstep(low, high, maskSample);

                if (_DebugMaskOnly > 0.5h)
                {
                    return half4(alpha, alpha, alpha, 1.0h);
                }

                half3 rgb = camColor.rgb;

                // Broadcast-grade edge despill: pull true interior foreground color inward along mask gradient
                // to eliminate white-wall/backlight halo fringe on semi-transparent hair and shoulder edges.
                if (alpha > 0.01h && alpha < 0.97h && _EdgeDespill > 0.001h)
                {
                    float2 gradStep = _MaskTex_TexelSize.xy * 1.25;
                    half gR = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2( gradStep.x * xDir, 0.0))).r;
                    half gL = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(-gradStep.x * xDir, 0.0))).r;
                    half gU = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(0.0,  gradStep.y * maskYDir))).r;
                    half gD = SAMPLE_TEXTURE2D(_MaskTex, sampler_MaskTex, saturate(maskUV + float2(0.0, -gradStep.y * maskYDir))).r;

                    float2 gradScreen = float2((float)(gR - gL), (float)(gU - gD));
                    float gradLenSq = dot(gradScreen, gradScreen);
                    if (gradLenSq > 1e-6)
                    {
                        float2 inwardDir = gradScreen * rsqrt(gradLenSq);
                        float2 inwardColorStep = float2(inwardDir.x * xDir, inwardDir.y * colorYDir) * (_MainTex_TexelSize.xy * 2.5);

                        half3 innerNear = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, saturate(colorUV + inwardColorStep)).rgb;
                        half3 innerDeep = SAMPLE_TEXTURE2D(_MainTex, sampler_MainTex, saturate(colorUV + inwardColorStep * 1.8)).rgb;
                        half3 innerColor = lerp(innerNear, innerDeep, saturate((1.0h - alpha) * 0.55h));

                        half despillMix = saturate((1.0h - alpha) * _EdgeDespill);
                        rgb = lerp(rgb, innerColor, despillMix);
                    }
                }

                // Subtle atmospheric lighting harmonization with current IP scene palette
                half3 warmedRgb = rgb * _WarmTint.rgb;
                half3 finalRgb = lerp(rgb, warmedRgb, saturate(_WarmStrength));

                return half4(finalRgb, alpha);
            }
            ENDHLSL
        }
    }

    FallBack Off
}
