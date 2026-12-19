#if UNITY_EDITOR
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using QingdaoDoorHouse.Sandwich;

namespace QingdaoDoorHouse.EditorTools
{
    /// <summary>
    /// One-click menu builder for the Phase 2 Landscape Chest-Up Sandwich AR Photo Booth scene:
    /// 1) Names empty Layers 8/9/10 in ProjectSettings/TagManager.asset to IP_Behind / IP_Person / IP_Front.
    /// 2) Configures crisp TextureImporter settings on the 6 Hackflows background PNGs (no NPOT blur/mipmap).
    /// 3) Creates/updates persistent URP materials: M_PersonCutout.mat, M_Backdrop.mat, M_AmbientMotes.mat.
    /// 4) Auto-binds the 4 real 3D .glb IP models (xuanqing, maiya, abai, maywind) and 6 backdrop PNGs.
    /// 5) Saves Assets/Scenes/SandwichDemo.unity ready to hit Play immediately.
    /// </summary>
    public static class SandwichDemoMenu
    {
        private const string MenuPath = "QingdaoDoorHouse/Create Sandwich AR Demo Scene";
        private const string CutoutShaderName = "QingdaoDoorHouse/URP_PersonCutout";
        private const string MaterialsDir = "Assets/Materials";
        private const string ScenesDir = "Assets/Scenes";
        private const string CutoutMaterialPath = "Assets/Materials/M_PersonCutout.mat";
        private const string BackdropMaterialPath = "Assets/Materials/M_Backdrop.mat";
        private const string MoteMaterialPath = "Assets/Materials/M_AmbientMotes.mat";
        private const string DemoScenePath = "Assets/Scenes/SandwichDemo.unity";

        private static readonly string[] IpModelPaths =
        {
            "Assets/Models/IP_Characters/xuanqing.glb",
            "Assets/Models/IP_Characters/maiya.glb",
            "Assets/Models/IP_Characters/abai.glb",
            "Assets/Models/IP_Characters/maywind.glb"
        };

        private static readonly string[] BackgroundTexturePaths =
        {
            "Assets/Textures/Backgrounds/bg_xuanqing.png",
            "Assets/Textures/Backgrounds/bg_maiya.png",
            "Assets/Textures/Backgrounds/bg_abai.png",
            "Assets/Textures/Backgrounds/bg_maywind.png",
            "Assets/Textures/Backgrounds/bg_porch.png",
            "Assets/Textures/Backgrounds/bg_facade_open.png"
        };

        [MenuItem(MenuPath, false, 10)]
        public static void CreateSandwichDemoScene()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())
            {
                return;
            }

            BuildAndSaveSandwichDemoScene();
        }

        /// <summary>
        /// Headless entry (no dialogs). Usage:
        /// Unity.exe -batchmode -nographics -quit -projectPath UnityApp
        ///   -executeMethod QingdaoDoorHouse.EditorTools.SandwichDemoMenu.CreateSandwichDemoSceneBatch
        /// </summary>
        public static void CreateSandwichDemoSceneBatch()
        {
            bool ok = BuildAndSaveSandwichDemoScene();
            if (!ok && Application.isBatchMode)
            {
                EditorApplication.Exit(1);
            }
        }

        /// <summary>
        /// Desktop-launcher entry point. Opens the prepared scene and enters Play
        /// mode so a double-click starts the AR booth without an editor click.
        /// </summary>
        public static void LaunchSandwichDemo()
        {
            if (!File.Exists(Path.Combine(Directory.GetCurrentDirectory(), DemoScenePath.Replace('/', Path.DirectorySeparatorChar))))
            {
                if (!BuildAndSaveSandwichDemoScene()) return;
            }

            EditorSceneManager.OpenScene(DemoScenePath, OpenSceneMode.Single);
            EditorApplication.delayCall += () => EditorApplication.isPlaying = true;
        }

        private static bool BuildAndSaveSandwichDemoScene()
        {
            // Ensure newly synced .glb and .png assets are imported before binding
            AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);

            EnsureSandwichLayers();
            EnsureFolder(MaterialsDir);
            EnsureFolder(ScenesDir);
            ConfigureBackgroundTextureImporters();

            Material cutoutMaterial = CreateOrUpdateCutoutMaterial();
            Material backdropMaterial = CreateOrUpdateBackdropMaterial();
            Material moteMaterial = CreateOrUpdateMoteMaterial();

            GameObject[] ipPrefabs = LoadIpModelPrefabs(out int loadedModels);
            Texture2D[] backgrounds = LoadBackgroundTextures(out int loadedBgs);

            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);

            GameObject rigGo = new GameObject("SandwichBoothRig");
            SandwichCameraInput camInput = rigGo.AddComponent<SandwichCameraInput>();
            camInput.EnableStandaloneHotkey = false;
            rigGo.AddComponent<MediaPipeSelfieSegmenter>();
            // Prefer PineaCam, but allow the optimized two-flow launcher to fall
            // back to a local webcam when the main station owns the CAM.
            SerializedObject camSo = new SerializedObject(camInput);
            SerializedProperty strictProp = camSo.FindProperty("strictPineaCamOnly");
            if (strictProp != null) strictProp.boolValue = false;
            SerializedProperty pollProp = camSo.FindProperty("pineaCamPollFps");
            if (pollProp != null) pollProp.floatValue = 24f;
            camSo.ApplyModifiedPropertiesWithoutUndo();
            EditorUtility.SetDirty(camInput);
            rigGo.AddComponent<MediaPipeGestureController>();
            SandwichBoothRig rig = rigGo.AddComponent<SandwichBoothRig>();
            AudioSource expoAudio = rigGo.AddComponent<AudioSource>();
            SandwichExpoFlow expoFlow = rigGo.AddComponent<SandwichExpoFlow>();

            // Wire SandwichExpoFlow.rig / .audioSource / .gestureController (private [SerializeField]s) via SerializedObject
            SerializedObject expoSo = new SerializedObject(expoFlow);
            SerializedProperty rigProp = expoSo.FindProperty("rig");
            if (rigProp != null) rigProp.objectReferenceValue = rig;
            SerializedProperty audioProp = expoSo.FindProperty("audioSource");
            if (audioProp != null) audioProp.objectReferenceValue = expoAudio;
            expoSo.ApplyModifiedPropertiesWithoutUndo();
            EditorUtility.SetDirty(expoFlow);

            // Phase 4: wire gesture controller + live-reality defaults on the rig and the expo flow.
            MediaPipeGestureController gesture = rigGo.GetComponent<MediaPipeGestureController>();
            SerializedObject rigSo = new SerializedObject(rig);
            SerializedProperty gestureProp = rigSo.FindProperty("gestureController");
            if (gestureProp != null) gestureProp.objectReferenceValue = gesture;
            SerializedProperty liveProp = rigSo.FindProperty("liveCameraRealityMode");
            if (liveProp != null) liveProp.boolValue = true;
            SerializedProperty fourthProp = rigSo.FindProperty("includeFourthIpInCycle");
            if (fourthProp != null) fourthProp.boolValue = true;
            rigSo.ApplyModifiedPropertiesWithoutUndo();
            EditorUtility.SetDirty(rig);

            SerializedObject expoSo2 = new SerializedObject(expoFlow);
            SerializedProperty gestureProp2 = expoSo2.FindProperty("gestureController");
            if (gestureProp2 != null) gestureProp2.objectReferenceValue = gesture;
            expoSo2.ApplyModifiedPropertiesWithoutUndo();
            EditorUtility.SetDirty(expoFlow);

            // Create dedicated 3-point lighting driven by Hackflows lighting.json
            GameObject lightsRoot = new GameObject("BoothLights");
            lightsRoot.transform.SetParent(rigGo.transform, false);
            Light keyLight = CreateDirectionalLight(lightsRoot.transform, "KeyLight_IP", new Color(1.0f, 0.945f, 0.812f), 1.46f, LightShadows.Soft);
            Light fillLight = CreateDirectionalLight(lightsRoot.transform, "FillLight_IP", new Color(0.659f, 0.898f, 0.933f), 0.56f, LightShadows.None);
            Light rimLight = CreateDirectionalLight(lightsRoot.transform, "RimLight_IP", new Color(1.0f, 0.922f, 0.737f), 0.95f, LightShadows.None);

            rig.ConfigurePhase2Assets(ipPrefabs, backgrounds, keyLight, fillLight, rimLight);
            rig.EnsureRigSetup(cutoutMaterial, backdropMaterial, moteMaterial);

            EditorUtility.SetDirty(rigGo);
            EditorUtility.SetDirty(rig);
            EditorSceneManager.MarkSceneDirty(scene);

            bool saved = EditorSceneManager.SaveScene(scene, DemoScenePath);
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();

            Selection.activeGameObject = rigGo;
            if (!Application.isBatchMode)
            {
                EditorGUIUtility.PingObject(rigGo);
            }

            if (saved)
            {
                Debug.Log(
                    $"[SandwichDemoMenu] 已创建 Phase 2 横屏半身拍照棚场景: {DemoScenePath}\n" +
                    $"已自动绑定: 3D .glb IP 模型 {loadedModels}/{IpModelPaths.Length} 个 | 手绘背景图 {loadedBgs}/{BackgroundTexturePaths.Length} 张\n" +
                    $"Layers: 8=IP_Behind(背景图+微光粒子), 9=IP_Person(高精度去白边/去路人半身人像), 10=IP_Front(4个真实3D IP前景)\n" +
                    $"建议将 Game 视图分辨率设为 16:9 (1920x1080) 后点击 Play！Phase 4 纯实景：松果 CAM 锁定全屏实景 + 前景 3D IP 正面对屏；手势：挥手换IP / 点赞切风格 / 平托到掌心 / 比耶拍照（后台调试键 Space/M/Tab/F/Esc 仍保留）。");
            }
            else
            {
                Debug.LogError($"[SandwichDemoMenu] 保存场景失败: {DemoScenePath}");
            }

            return saved;
        }

        private static GameObject[] LoadIpModelPrefabs(out int loadedCount)
        {
            GameObject[] result = new GameObject[IpModelPaths.Length];
            loadedCount = 0;

            for (int i = 0; i < IpModelPaths.Length; i++)
            {
                string path = IpModelPaths[i];
                GameObject go = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                if (go == null)
                {
                    // Fallback scan of sub-assets in case glTFast registered the root prefab as a sub-asset
                    UnityEngine.Object[] all = AssetDatabase.LoadAllAssetsAtPath(path);
                    if (all != null)
                    {
                        for (int j = 0; j < all.Length; j++)
                        {
                            if (all[j] is GameObject candidate && candidate.transform.parent == null)
                            {
                                go = candidate;
                                break;
                            }
                        }
                    }
                }

                if (go != null)
                {
                    result[i] = go;
                    loadedCount++;
                }
                else
                {
                    Debug.LogWarning($"[SandwichDemoMenu] 未找到 3D IP 模型: {path}");
                }
            }

            return result;
        }

        private static Texture2D[] LoadBackgroundTextures(out int loadedCount)
        {
            Texture2D[] result = new Texture2D[BackgroundTexturePaths.Length];
            loadedCount = 0;

            for (int i = 0; i < BackgroundTexturePaths.Length; i++)
            {
                string path = BackgroundTexturePaths[i];
                Texture2D tex = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
                if (tex != null)
                {
                    result[i] = tex;
                    loadedCount++;
                }
                else
                {
                    Debug.LogWarning($"[SandwichDemoMenu] 未找到背景图: {path}");
                }
            }

            return result;
        }

        private static void ConfigureBackgroundTextureImporters()
        {
            for (int i = 0; i < BackgroundTexturePaths.Length; i++)
            {
                string path = BackgroundTexturePaths[i];
                TextureImporter importer = AssetImporter.GetAtPath(path) as TextureImporter;
                if (importer == null)
                {
                    continue;
                }

                bool changed = false;
                if (importer.textureType != TextureImporterType.Default)
                {
                    importer.textureType = TextureImporterType.Default;
                    changed = true;
                }
                if (!importer.sRGBTexture)
                {
                    importer.sRGBTexture = true;
                    changed = true;
                }
                if (importer.mipmapEnabled)
                {
                    importer.mipmapEnabled = false;
                    changed = true;
                }
                if (importer.npotScale != TextureImporterNPOTScale.None)
                {
                    importer.npotScale = TextureImporterNPOTScale.None;
                    changed = true;
                }
                if (importer.wrapMode != TextureWrapMode.Clamp)
                {
                    importer.wrapMode = TextureWrapMode.Clamp;
                    changed = true;
                }
                if (importer.maxTextureSize < 4096)
                {
                    importer.maxTextureSize = 4096;
                    changed = true;
                }

                if (changed)
                {
                    importer.SaveAndReimport();
                }
            }
        }

        private static void EnsureSandwichLayers()
        {
            UnityEngine.Object[] tagAssets = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TagManager.asset");
            if (tagAssets == null || tagAssets.Length == 0)
            {
                Debug.LogWarning("[SandwichDemoMenu] 无法读取 ProjectSettings/TagManager.asset，运行时将自动退回整数层号 8/9/10。");
                return;
            }

            SerializedObject tagManager = new SerializedObject(tagAssets[0]);
            SerializedProperty layersProp = tagManager.FindProperty("layers");
            if (layersProp == null || !layersProp.isArray)
            {
                Debug.LogWarning("[SandwichDemoMenu] TagManager.asset 中未找到 layers 数组。");
                return;
            }

            bool modified = false;
            modified |= SetLayerIfEmpty(layersProp, SandwichBoothRig.FallbackLayerBehind, SandwichBoothRig.LayerNameBehind);
            modified |= SetLayerIfEmpty(layersProp, SandwichBoothRig.FallbackLayerPerson, SandwichBoothRig.LayerNamePerson);
            modified |= SetLayerIfEmpty(layersProp, SandwichBoothRig.FallbackLayerFront, SandwichBoothRig.LayerNameFront);

            if (modified)
            {
                tagManager.ApplyModifiedPropertiesWithoutUndo();
                AssetDatabase.SaveAssets();
                Debug.Log("[SandwichDemoMenu] 已自动命名空层: Layer 8=IP_Behind, Layer 9=IP_Person, Layer 10=IP_Front。");
            }
        }

        private static bool SetLayerIfEmpty(SerializedProperty layersProp, int index, string expectedName)
        {
            if (index < 0 || index >= layersProp.arraySize)
            {
                return false;
            }

            SerializedProperty elem = layersProp.GetArrayElementAtIndex(index);
            string current = elem.stringValue;
            if (string.IsNullOrWhiteSpace(current))
            {
                elem.stringValue = expectedName;
                return true;
            }

            if (current != expectedName)
            {
                Debug.LogWarning(
                    $"[SandwichDemoMenu] Layer {index} 已被占用为 '{current}'（未覆盖）；SandwichBoothRig 将继续按整数层号 {index} 安全渲染。");
            }
            return false;
        }

        private static Material CreateOrUpdateCutoutMaterial()
        {
            Shader shader = Shader.Find(CutoutShaderName);
            if (shader == null)
            {
                Debug.LogError($"[SandwichDemoMenu] 未找到 Shader '{CutoutShaderName}'，请确认 Assets/Shaders/URP_PersonCutout.shader 编译无报错。");
                return null;
            }

            Material mat = AssetDatabase.LoadAssetAtPath<Material>(CutoutMaterialPath);
            if (mat == null)
            {
                mat = new Material(shader);
                ApplyDefaultCutoutMaterialValues(mat);
                AssetDatabase.CreateAsset(mat, CutoutMaterialPath);
            }
            else
            {
                mat.shader = shader;
                ApplyDefaultCutoutMaterialValues(mat);
                EditorUtility.SetDirty(mat);
            }

            AssetDatabase.SaveAssets();
            return mat;
        }

        private static void ApplyDefaultCutoutMaterialValues(Material mat)
        {
            mat.SetFloat("_MirrorX", 1f);
            mat.SetFloat("_FlipY", 0f);
            mat.SetFloat("_FlipMaskY", 0f);
            mat.SetFloat("_MaskThreshold", 0.54f);
            mat.SetFloat("_EdgeFeather", 0.065f);
            mat.SetFloat("_ColorGuideStrength", 28.0f);
            mat.SetFloat("_MaskShrink", 0.65f);
            mat.SetFloat("_EdgeDespill", 0.80f);
            mat.SetColor("_WarmTint", new Color(1.0f, 0.955f, 0.895f, 1.0f));
            mat.SetFloat("_WarmStrength", 0.10f);
            mat.SetFloat("_DebugMaskOnly", 0f);
        }

        private static Material CreateOrUpdateBackdropMaterial()
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader == null) shader = Shader.Find("Unlit/Texture");
            if (shader == null) return null;

            Material mat = AssetDatabase.LoadAssetAtPath<Material>(BackdropMaterialPath);
            if (mat == null)
            {
                mat = new Material(shader);
                mat.SetColor("_BaseColor", Color.white);
                AssetDatabase.CreateAsset(mat, BackdropMaterialPath);
            }
            else
            {
                mat.shader = shader;
                mat.SetColor("_BaseColor", Color.white);
                EditorUtility.SetDirty(mat);
            }

            AssetDatabase.SaveAssets();
            return mat;
        }

        private static Material CreateOrUpdateMoteMaterial()
        {
            Shader shader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            if (shader == null) shader = Shader.Find("Particles/Standard Unlit");
            if (shader == null) shader = Shader.Find("Universal Render Pipeline/Unlit");
            if (shader == null) return null;

            Material mat = AssetDatabase.LoadAssetAtPath<Material>(MoteMaterialPath);
            if (mat == null)
            {
                mat = new Material(shader);
                SandwichBoothRig.ConfigureAdditiveParticleMaterial(mat);
                AssetDatabase.CreateAsset(mat, MoteMaterialPath);
            }
            else
            {
                mat.shader = shader;
                SandwichBoothRig.ConfigureAdditiveParticleMaterial(mat);
                EditorUtility.SetDirty(mat);
            }

            AssetDatabase.SaveAssets();
            return mat;
        }

        private static Light CreateDirectionalLight(Transform parent, string lightName, Color color, float intensity, LightShadows shadows)
        {
            GameObject lightGo = new GameObject(lightName);
            lightGo.transform.SetParent(parent, false);
            Light lightComp = lightGo.AddComponent<Light>();
            lightComp.type = LightType.Directional;
            lightComp.color = color;
            lightComp.intensity = intensity;
            lightComp.shadows = shadows;
            return lightComp;
        }

        private static void EnsureFolder(string assetFolderPath)
        {
            if (AssetDatabase.IsValidFolder(assetFolderPath))
            {
                return;
            }

            string normalized = assetFolderPath.Replace("\\", "/");
            string parent = Path.GetDirectoryName(normalized)?.Replace("\\", "/");
            string folderName = Path.GetFileName(normalized);
            if (!string.IsNullOrEmpty(parent) && !AssetDatabase.IsValidFolder(parent))
            {
                EnsureFolder(parent);
            }
            AssetDatabase.CreateFolder(parent, folderName);
        }
    }
}
#endif
