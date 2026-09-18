using UnityEngine;

namespace MedicalSimulator.Phantom
{
    public class PhantomManager : MonoBehaviour
    {
        [Header("Phantom Layers")]
        [SerializeField] private GameObject skinMesh;
        [SerializeField] private GameObject internalAnatomyMesh;
        [SerializeField] private TargetRegion targetRegion;

        public TargetRegion Target => targetRegion;

        public void SetSkinTransparency(float alpha)
        {
            if (skinMesh != null && skinMesh.TryGetComponent<Renderer>(out var renderer))
            {
                Color c = renderer.material.color;
                c.a = Mathf.Clamp01(alpha);
                renderer.material.color = c;
            }
        }
    }
}
