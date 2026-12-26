"""The software under test: three small devices, called every 10 ms. Each one can have a planted bug."""
CYCLE = 10      # ms


class Window:
    BUGS = {"force_from_100": "turns back at exactly 100 N", "force_from_110": "turns back only above 110 N", "slow_turn": "turns back after 200 ms", "short_turn": "turns back for only 0.5 s",
            "endless_turn": "does not stop after turning back", "no_child_lock": "ignores the child lock", "half_child_lock": "child lock works only for up", "slow_off": "stops 300 ms after the ignition is off",
            "no_end": "pushes against the closed window", "stuck_closed": "does not open a closed window", "deaf_down": "ignores the button down"}

    def __init__(self, bug=None):
        self.bug, self.motor, self.over, self.back, self.blocked, self.off = bug, "stop", 0, 0, False, 0

    def step(self, i):
        self.off = self.off + CYCLE if i["ignition"] == "off" else 0
        if self.off > (300 if self.bug == "slow_off" else 0):
            self.motor, self.over, self.back, self.blocked = "stop", 0, 0, False
            return {"motor": self.motor}
        if self.off:
            return {"motor": self.motor}
        limit = {"force_from_100": 99, "force_from_110": 110}.get(self.bug, 100)
        self.over = self.over + CYCLE if self.motor == "up" and i["force"] > limit else 0
        if self.over >= (200 if self.bug == "slow_turn" else 50):
            self.back, self.blocked, self.over = (500 if self.bug == "short_turn" else 1200), True, 0
        if i["button"] != "up" and not self.back:
            self.blocked = False
        locked = i["child_lock"] == "on" and self.bug != "no_child_lock" and not (self.bug == "half_child_lock" and i["button"] == "down")
        if self.back:
            self.motor = "down"
            if self.bug != "endless_turn":
                self.back -= CYCLE
        elif locked or self.blocked or i["button"] == "none":
            self.motor = "stop"
        elif i["button"] == "up":
            self.motor = "stop" if i["position"] >= 100 and self.bug != "no_end" else "up"
        else:
            self.motor = "stop" if self.bug == "deaf_down" or self.bug == "stuck_closed" and i["position"] >= 100 else "down"
        return {"motor": self.motor}


class Limiter:
    BUGS = {"too_early": "limits already at the set speed", "always_active": "limits although it is off", "pedal_from_95": "overruled at exactly 95 %", "no_overrule": "cannot be overruled", "warn_from_10": "warns at exactly 10 km/h too fast",
            "warn_early": "warns after 1 s", "warn_late": "warns after 4 s", "warn_when_off": "warns although it is off", "no_30": "does not accept a set speed of 30 km/h", "any_set_speed": "accepts 29 km/h", "slow_limit": "limits after 400 ms"}

    def __init__(self, bug=None):
        self.bug, self.fast, self.much = bug, 0, 0

    def step(self, i):
        b = self.bug
        active = i["active"] == "on"
        allowed = i["set_speed"] >= {"no_30": 31, "any_set_speed": 0}.get(b, 30)
        overruled = i["pedal"] > (94 if b == "pedal_from_95" else 95) and b != "no_overrule"
        over = i["speed"] - i["set_speed"]
        want = (active or b == "always_active") and allowed and not overruled and over > (-1 if b == "too_early" else 0)
        self.fast = self.fast + CYCLE if want else 0
        self.much = self.much + CYCLE if (active or b == "warn_when_off") and over > (9 if b == "warn_from_10" else 10) else 0
        return {"limiting": "on" if self.fast >= (400 if b == "slow_limit" else 100) else "off", "warning": "on" if self.much > {"warn_early": 1000, "warn_late": 4000}.get(b, 2100) else "off"}


class Pump:
    BUGS = {"no_500": "does not run at 500 ml/h", "runs_501": "runs at 501 ml/h", "runs_0": "runs at 0 ml/h", "pressure_from_800": "alarm at exactly 800 mbar", "pressure_at_once": "pressure alarm after 100 ms", "pressure_slow": "pressure alarm after 1.5 s",
            "air_slow": "reacts to air after 300 ms", "air_silent": "stops for air, but without an alarm", "battery_from_20": "battery alarm at exactly 20 %", "battery_stops": "stops when the battery is low", "forgets_alarm": "starts again when the reason is gone",
            "low_first": "shows the low alarm and not the high one"}

    def __init__(self, bug=None):
        self.bug, self.over, self.air, self.high, self.silent = bug, 0, 0, False, False

    def step(self, i):
        b, start = self.bug, i["start"] == "on"
        self.over = self.over + CYCLE if i["pressure"] > (799 if b == "pressure_from_800" else 800) else 0
        self.air = self.air + CYCLE if i["air"] == "yes" else 0
        air = self.air >= (300 if b == "air_slow" else 30)
        reason = air or self.over > {"pressure_at_once": 100, "pressure_slow": 1500}.get(b, 550)
        self.silent = air and b == "air_silent"
        self.high = reason or self.high and start and b != "forgets_alarm"
        low = i["battery"] < (21 if b == "battery_from_20" else 20)
        fits = (0 if b == "runs_0" else 1) <= i["rate"] <= {"no_500": 499, "runs_501": 501}.get(b, 500)
        runs = start and fits and not self.high and not (low and b == "battery_stops")
        alarm = "low" if low and (b == "low_first" or not self.high) else "high" if self.high and not self.silent else "none"
        return {"pump": "on" if runs else "off", "alarm": alarm}


DEVICES = {"window": Window, "limiter": Limiter, "pump": Pump}
