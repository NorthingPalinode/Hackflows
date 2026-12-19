using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.Video;

namespace QingdaoDoorHouse
{
    public enum CharacterAnimState
    {
        Idle,
        Talk,
        Wave,
        Cheer
    }

    [Serializable]
    public class IpCharacterSlot
    {
        public string ipId;
        [Header("3D Model (Plan A: Tripo3D/Meshy .glb or .fbx)")]
        public GameObject model3DRoot;
        public Animator animator;

        [Header("2D / Short Video Degradation (Plan B)")]
        public Sprite fallback2DSprite;
        public VideoClip idleVideoClip;
        public VideoClip talkVideoClip;
        public VideoClip waveVideoClip;
        public VideoClip cheerVideoClip;
    }

    /// <summary>
    /// Controls 3D IP animation triggers (Idle/Talk/Wave/Cheer),
    /// drives lively bounce & head-nod directly from AudioSource RMS output volume,
    /// and cleanly degrades to 2D sprite / looping short video when 3D models are not yet imported.
    /// </summary>
    public class CharacterController3D : MonoBehaviour
    {
        [Header("Audio Source (Voice Playback & RMS Bounce)")]
        [SerializeField] private AudioSource voiceAudioSource;
        [SerializeField] private int rmsSampleCount = 256;
        [SerializeField] private float bounceHeight = 0.14f;
        [SerializeField] private float nodMaxAngle = 9.0f;
        [SerializeField] private float scalePulseAmount = 0.06f;
        [SerializeField] private float volumeGain = 6.5f;
        [SerializeField] private float smoothingSpeed = 14f;

        [Header("Idle Breathing Motion")]
        [SerializeField] private float idleBobAmplitude = 0.025f;
        [SerializeField] private float idleBobFrequency = 2.0f;

        [Header("3D Stage & Plan B Degradation UI")]
        [SerializeField] private Transform stageRoot;
        [SerializeField] private Image fallback2DImage;
        [SerializeField] private RawImage fallbackVideoSurface;
        [SerializeField] private VideoPlayer fallbackVideoPlayer;

        [Header("6 Qingdao IP Character Slots")]
        [SerializeField] private List<IpCharacterSlot> characterSlots = new List<IpCharacterSlot>();

        public string CurrentIpId { get; private set; } = "azhu";
        public CharacterAnimState CurrentState { get; private set; } = CharacterAnimState.Idle;
        public float CurrentRmsVolume => _smoothedRms;
        public bool IsSpeaking => voiceAudioSource != null && voiceAudioSource.isPlaying;

        private IpCharacterSlot _activeSlot;
        private Transform _activeBounceTarget;
        private Vector3 _baseLocalPos;
        private Quaternion _baseLocalRot = Quaternion.identity;
        private Vector3 _baseLocalScale = Vector3.one;
        private bool _hasCapturedBaseTransform;

        private float[] _sampleBuffer;
        private float _smoothedRms;
        private Vector3 _arTargetOffset;

        private void Awake()
        {
            if (voiceAudioSource == null)
            {
                voiceAudioSource = GetComponent<AudioSource>();
                if (voiceAudioSource == null)
                {
                    voiceAudioSource = gameObject.AddComponent<AudioSource>();
                }
            }

            voiceAudioSource.playOnAwake = false;
            voiceAudioSource.loop = false;

            int validSamples = Mathf.ClosestPowerOfTwo(Mathf.Clamp(rmsSampleCount, 64, 1024));
            _sampleBuffer = new float[validSamples];

            EnsureDefaultSlots();
            SelectIp(CurrentIpId);
        }

        private void Update()
        {
            UpdateAudioRmsMotion(Time.deltaTime);
        }

        public void SelectIp(string ipId)
        {
            CurrentIpId = LocalAiClient.NormalizeIpId(ipId);
            RestoreActiveTargetTransform();

            _activeSlot = null;
            for (int i = 0; i < characterSlots.Count; i++)
            {
                IpCharacterSlot slot = characterSlots[i];
                if (slot == null)
                {
                    continue;
                }

                bool isMatch = string.Equals(slot.ipId, CurrentIpId, StringComparison.OrdinalIgnoreCase);
                if (slot.model3DRoot != null)
                {
                    slot.model3DRoot.SetActive(isMatch);
                }

                if (isMatch)
                {
                    _activeSlot = slot;
                }
            }

            bool has3DModel = _activeSlot != null && _activeSlot.model3DRoot != null;
            if (has3DModel)
            {
                SetBounceTarget(_activeSlot.model3DRoot.transform);
                SetPlanBVisualsVisible(false, false);
            }
            else
            {
                ApplyPlanBFallbackVisuals(_activeSlot, CurrentState);
            }

            SetAnimState(CurrentState);
        }

        public void SetAnimState(CharacterAnimState state)
        {
            CurrentState = state;
            string triggerName = state.ToString();

            if (_activeSlot != null && _activeSlot.animator != null && _activeSlot.animator.runtimeAnimatorController != null)
            {
                if (HasAnimatorParameter(_activeSlot.animator, triggerName))
                {
                    _activeSlot.animator.SetTrigger(triggerName);
                }
            }
            else if (_activeSlot == null || _activeSlot.model3DRoot == null)
            {
                ApplyPlanBFallbackVisuals(_activeSlot, state);
            }
        }

        public void PlayIdle() => SetAnimState(CharacterAnimState.Idle);
        public void PlayTalk() => SetAnimState(CharacterAnimState.Talk);
        public void PlayWave() => SetAnimState(CharacterAnimState.Wave);
        public void PlayCheer() => SetAnimState(CharacterAnimState.Cheer);

        public void PlayVoice(AudioClip clip)
        {
            if (voiceAudioSource == null)
            {
                return;
            }

            voiceAudioSource.Stop();
            if (clip != null)
            {
                voiceAudioSource.clip = clip;
                voiceAudioSource.Play();
            }

            PlayTalk();
        }

        public void StopVoice()
        {
            if (voiceAudioSource != null && voiceAudioSource.isPlaying)
            {
                voiceAudioSource.Stop();
            }
        }

        /// <summary>
        /// Gently shifts the 3D IP anchor to follow the locked primary visitor during AR PhotoReady.
        /// </summary>
        public void FollowPrimarySubject(TrackedSubject subject)
        {
            float offsetX = Mathf.Clamp((subject.NormalizedCenter.x - 0.5f) * 1.2f, -0.55f, 0.55f);
            float offsetY = Mathf.Clamp((0.5f - subject.NormalizedCenter.y) * 0.45f, -0.25f, 0.30f);
            _arTargetOffset = new Vector3(offsetX, offsetY, 0f);
        }

        public void ResetArOffset()
        {
            _arTargetOffset = Vector3.zero;
        }

        private void UpdateAudioRmsMotion(float deltaTime)
        {
            float targetRms = 0f;
            if (voiceAudioSource != null && voiceAudioSource.isPlaying && _sampleBuffer != null)
            {
                voiceAudioSource.GetOutputData(_sampleBuffer, 0);
                float sumSquares = 0f;
                for (int i = 0; i < _sampleBuffer.Length; i++)
                {
                    float s = _sampleBuffer[i];
                    sumSquares += s * s;
                }

                float rms = Mathf.Sqrt(sumSquares / _sampleBuffer.Length);
                targetRms = Mathf.Clamp01(rms * volumeGain);
            }

            _smoothedRms = Mathf.Lerp(_smoothedRms, targetRms, 1f - Mathf.Exp(-smoothingSpeed * deltaTime));

            if (_activeBounceTarget == null || !_hasCapturedBaseTransform)
            {
                return;
            }

            float time = Time.time;
            float idleBob = Mathf.Sin(time * idleBobFrequency) * idleBobAmplitude;
            float speechBounce = _smoothedRms * bounceHeight;
            float cheerBoost = CurrentState == CharacterAnimState.Cheer
                ? Mathf.Abs(Mathf.Sin(time * 7.5f)) * bounceHeight * 0.65f
                : 0f;

            Vector3 desiredPos = _baseLocalPos + _arTargetOffset + new Vector3(0f, idleBob + speechBounce + cheerBoost, 0f);
            _activeBounceTarget.localPosition = Vector3.Lerp(
                _activeBounceTarget.localPosition,
                desiredPos,
                1f - Mathf.Exp(-10f * deltaTime));

            float nodPitch = Mathf.Sin(time * 14f) * nodMaxAngle * _smoothedRms;
            float waveRoll = CurrentState == CharacterAnimState.Wave
                ? Mathf.Sin(time * 5.5f) * 6f
                : Mathf.Sin(time * 1.4f) * 1.5f;
            _activeBounceTarget.localRotation = _baseLocalRot * Quaternion.Euler(nodPitch, 0f, waveRoll);

            float scaleY = 1f + _smoothedRms * scalePulseAmount;
            float scaleXZ = 1f - _smoothedRms * (scalePulseAmount * 0.45f);
            _activeBounceTarget.localScale = new Vector3(
                _baseLocalScale.x * scaleXZ,
                _baseLocalScale.y * scaleY,
                _baseLocalScale.z * scaleXZ);
        }

        private void ApplyPlanBFallbackVisuals(IpCharacterSlot slot, CharacterAnimState state)
        {
            VideoClip clip = GetVideoClipForState(slot, state);
            if (clip != null && fallbackVideoPlayer != null)
            {
                SetPlanBVisualsVisible(false, true);
                if (fallbackVideoPlayer.clip != clip)
                {
                    fallbackVideoPlayer.clip = clip;
                    fallbackVideoPlayer.isLooping = true;
                    fallbackVideoPlayer.Play();
                }

                if (fallbackVideoSurface != null)
                {
                    SetBounceTarget(fallbackVideoSurface.transform);
                    return;
                }
            }

            if (slot != null && slot.fallback2DSprite != null && fallback2DImage != null)
            {
                fallback2DImage.sprite = slot.fallback2DSprite;
                SetPlanBVisualsVisible(true, false);
                SetBounceTarget(fallback2DImage.transform);
                return;
            }

            SetPlanBVisualsVisible(false, false);
            if (stageRoot != null)
            {
                SetBounceTarget(stageRoot);
            }
            else
            {
                _activeBounceTarget = null;
                _hasCapturedBaseTransform = false;
            }
        }

        private void SetPlanBVisualsVisible(bool show2D, bool showVideo)
        {
            if (fallback2DImage != null)
            {
                fallback2DImage.gameObject.SetActive(show2D);
            }

            if (fallbackVideoSurface != null)
            {
                fallbackVideoSurface.gameObject.SetActive(showVideo);
            }

            if (!showVideo && fallbackVideoPlayer != null && fallbackVideoPlayer.isPlaying)
            {
                fallbackVideoPlayer.Stop();
            }
        }

        private static VideoClip GetVideoClipForState(IpCharacterSlot slot, CharacterAnimState state)
        {
            if (slot == null)
            {
                return null;
            }

            switch (state)
            {
                case CharacterAnimState.Talk:
                    return slot.talkVideoClip != null ? slot.talkVideoClip : slot.idleVideoClip;
                case CharacterAnimState.Wave:
                    return slot.waveVideoClip != null ? slot.waveVideoClip : slot.idleVideoClip;
                case CharacterAnimState.Cheer:
                    return slot.cheerVideoClip != null ? slot.cheerVideoClip : slot.idleVideoClip;
                default:
                    return slot.idleVideoClip;
            }
        }

        private void SetBounceTarget(Transform target)
        {
            if (_activeBounceTarget == target && _hasCapturedBaseTransform)
            {
                return;
            }

            RestoreActiveTargetTransform();
            _activeBounceTarget = target;
            if (_activeBounceTarget != null)
            {
                _baseLocalPos = _activeBounceTarget.localPosition;
                _baseLocalRot = _activeBounceTarget.localRotation;
                _baseLocalScale = _activeBounceTarget.localScale;
                _hasCapturedBaseTransform = true;
            }
            else
            {
                _hasCapturedBaseTransform = false;
            }
        }

        private void RestoreActiveTargetTransform()
        {
            if (_activeBounceTarget != null && _hasCapturedBaseTransform)
            {
                _activeBounceTarget.localPosition = _baseLocalPos;
                _activeBounceTarget.localRotation = _baseLocalRot;
                _activeBounceTarget.localScale = _baseLocalScale;
            }
        }

        private static bool HasAnimatorParameter(Animator animator, string paramName)
        {
            AnimatorControllerParameter[] parameters = animator.parameters;
            for (int i = 0; i < parameters.Length; i++)
            {
                if (parameters[i].name == paramName)
                {
                    return true;
                }
            }

            return false;
        }

        private void EnsureDefaultSlots()
        {
            if (characterSlots == null)
            {
                characterSlots = new List<IpCharacterSlot>();
            }

            for (int i = 0; i < LocalAiClient.DefaultIpIds.Length; i++)
            {
                string id = LocalAiClient.DefaultIpIds[i];
                bool exists = false;
                for (int j = 0; j < characterSlots.Count; j++)
                {
                    if (characterSlots[j] != null && characterSlots[j].ipId == id)
                    {
                        exists = true;
                        break;
                    }
                }

                if (!exists)
                {
                    characterSlots.Add(new IpCharacterSlot { ipId = id });
                }
            }
        }
    }
}
