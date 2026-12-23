"""Anomaly 04: Fix the crashing lunar lander vertical PID autopilot!

Run `./space-lab check 4` after editing this file.
"""


class LanderVerticalPID:
    """1D vertical descent throttle controller for lunar powered landing."""

    def __init__(self) -> None:
        self.kp = 0.25
        self.ki = 0.02
        self.kd = 0.06
        self.integral = 0.0
        self.prev_error = 0.0
        self.initialized = False

    def compute_throttle(
        self,
        target_vy: float,
        current_vy: float,
        dt: float,
        gravity: float,
        max_accel: float,
    ) -> float:
        """Return engine throttle in [0.0, 1.0] to track target_vy (m/s, negative = descending)."""
        # BUG 1: Sign is inverted! Falling too fast means current_vy < target_vy,
        # so error should be (target_vy - current_vy) > 0 to INCREASE throttle.
        error = current_vy - target_vy

        self.integral += error * dt
        d_err = 0.0 if not self.initialized else (error - self.prev_error) / dt
        self.initialized = True
        self.prev_error = error

        # BUG 2: Missing gravity hover feed-forward (gravity / max_accel) and inverted feedback!
        raw = self.kp * error + self.ki * self.integral - self.kd * d_err
        return max(0.0, min(1.0, raw))
