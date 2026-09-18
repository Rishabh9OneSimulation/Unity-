using UnityEngine;

namespace MedicalSimulator.Procedure
{
    public class NeedleInsertionManager : MonoBehaviour
    {
        [SerializeField] private Transform needleTipTransform;
        [SerializeField] private Transform skinEntryPointTransform;

        public float InsertionDepth { get; private set; }

        private void Update()
        {
            if (needleTipTransform != null && skinEntryPointTransform != null)
            {
                float d = Vector3.Distance(needleTipTransform.position, skinEntryPointTransform.position);
                InsertionDepth = d;
            }
        }
    }
}
