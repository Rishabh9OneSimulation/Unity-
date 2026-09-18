class OwnershipLogic:
    """Manages permanent tool ownership (ownsProbe for Left, ownsNeedle for Right)."""

    def __init__(self):
        self.owns_probe = False
        self.owns_needle = False

    def update_ownership(self, is_calibrated: bool, left_tracked: bool, right_tracked: bool):
        """Latches probe ownership to Left and needle to Right independently when tracked or calibrated."""
        if left_tracked or is_calibrated:
            self.owns_probe = True
        if right_tracked or is_calibrated:
            self.owns_needle = True
        return {
            "ownsProbe": self.owns_probe,
            "ownsNeedle": self.owns_needle
        }
