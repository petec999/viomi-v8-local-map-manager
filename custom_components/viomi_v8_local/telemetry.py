# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
"""Read-only Viomi legacy protocol decoding. Unknown values stay unknown."""
import math

CORE=("run_state","err_state","battary_life","s_time","s_area","suction_grade")
EXTRA=("box_type","water_grade","is_mop","mop_type","mop_route","repeat_state","v_state",
       "cur_mapid","map_num","has_map","remember_map","is_charge")
FANS={0:"Silent",1:"Standard",2:"Medium",3:"Turbo"}
STATES={0:"idle",1:"idle",2:"idle",3:"cleaning",4:"returning",5:"docked",6:"cleaning"}
NORMAL_ERRORS={0,2102,2103,2104,2105,2110}
STATUS_MESSAGES={
    0: "No error",
    2102: "Returning to dock",
    2103: "Charging",
    2104: "Returning to dock",
    2105: "Battery charged",
    2110: "Self-test",
}
ERROR_MESSAGES={
    500: ("Lidar not responding", "Check the lidar for obstruction."),
    501: ("Drive wheels blocked", "Check both drive wheels."),
    502: ("Low battery", "Charge the vacuum."),
    503: ("Dust bin missing", "Check the dust bin."),
    507: ("Localization failed", "Community-reported code; check map and location."),
    508: ("Uneven surface", "Move the robot to a level surface."),
    509: ("Cliff sensor fault", "Check the cliff sensors."),
    510: ("Bumper fault", "Check the bumper."),
    511: ("Unable to return to dock", "Check dock access."),
    512: ("Unable to return to dock", "Check dock access."),
    513: ("Navigation fault", "Check obstacles and map."),
    514: ("Vacuum stuck", "Move it to clear floor."),
    515: ("Charging fault", "Check charging contacts and dock power."),
    516: ("Mop temperature fault", "Let the mop module cool."),
    521: ("Water tank missing", "Fit the water tank."),
    522: ("Mop missing", "Fit the mop module."),
    525: ("Insufficient water", "Refill the tank."),
    527: ("Remove mop", "Remove the mop module."),
    528: ("Dust bin missing", "Check the bin."),
    529: ("Mop and water tank missing", "Check both attachments."),
    530: ("Mop and water tank missing", "Check both attachments."),
    531: ("Water tank missing", "Fit the tank."),
    2100: ("Low battery", "Charge the vacuum."),
    2101: ("Low battery; waiting to recharge", "Cleaning may resume after charging."),
    2108: ("Possible return to previous position", "Meaning unconfirmed on 0017."),
    2109: ("Possible repeat cleaning", "Meaning unconfirmed on 0017."),
}

class PoseFilter:
    """Ignore a possible origin placeholder only on the first usable fix."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.first = True

    def accept(self, x, y):
        if not (math.isfinite(x) and math.isfinite(y) and abs(x) < 100 and abs(y) < 100):
            return False
        first, self.first = self.first, False
        return not (first and x == 0 and y == 0)


def error_details(code):
    if code is None:
        return None, None
    if code in STATUS_MESSAGES:
        return STATUS_MESSAGES[code], None
    return ERROR_MESSAGES.get(code,(f"Unconfirmed code {code:g}","Check the vacuum or vendor app."))

def numeric(v,lo=0,hi=1e12):
    return v if type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi else None

def label(v,options):
    return options.get(v) if type(v) is int else None

def flag(v):
    return {0:"off",1:"on"}.get(v) if type(v) in (int,bool) else None

def decode(raw):
    get=raw.get
    code=numeric(get("err_state"),0,100000)
    activity=label(get("run_state"),STATES)
    if code is not None and code not in NORMAL_ERRORS:
        activity="error"
    message,hint=error_details(code)
    return {
        "activity":activity,"error_code":code,"error_message":message,"error_hint":hint,
        "battery_level":numeric(get("battary_life"),0,100),
        "cleaning_time":numeric(get("s_time"),0,100000),
        "cleaned_area":numeric(get("s_area"),0,100000),
        "fan_speed":label(get("suction_grade"),FANS),
        "bin_type":label(get("box_type"),{0:"none",1:"dust",2:"water",3:"combined"}),
        "water_grade":label(get("water_grade"),{11:"low",12:"medium",13:"high"}),
        "cleaning_mode":label(get("is_mop"),{0:"vacuum",1:"vacuum_and_mop",2:"mop",3:"zone",4:"spot"}),
        "mop_attached":flag(get("mop_type")),
        "mop_route":label(get("mop_route"),{0:"S",1:"Y"}),
        "repeat_cleaning":flag(get("repeat_state")),
        "voice_volume":numeric(get("v_state"),0,100),
        "map_id":map_id(get("cur_mapid")),
        "map_count":numeric(get("map_num"),0,1000),
        "has_map":flag(get("has_map")),"remember_map":flag(get("remember_map")),
        "charging":label(get("is_charge"),{0:"on",1:"off"}),
    }

def consumables(raw):
    if not isinstance(raw,(list,tuple)) or len(raw)!=4:
        return {}
    result={}
    for key,value,total in zip(("main_brush","side_brush","filter","mop"),raw,(360,180,180,180)):
        hours=numeric(value,0,1000000)
        if hours is None:
            continue
        result[key+"_used"]=hours
        result[key+"_left"]=max(0,total-hours)
        result[key+"_remaining_pct"]=round(max(0,min(100,100*(total-hours)/total)),1)
    return result

def read_props(device,keys,batch=False):
    data={}
    for i in range(0,len(keys),4 if batch else 1):
        chunk=list(keys[i:i+(4 if batch else 1)])
        values=device.send("get_prop",chunk,retry_count=1)
        if not isinstance(values,(list,tuple)) or len(values)!=len(chunk):
            raise ValueError("Viomi response length mismatch")
        data.update(zip(chunk,values))
    return data

def map_id(value):
    # Accept legacy firmware returning decimal strings or integral floats.
    if type(value) is str and value.isascii() and value.isdecimal() and len(value)<=20:
        value=int(value)
    if type(value) is float and math.isfinite(value) and value.is_integer():
        value=int(value)
    return str(value) if type(value) is int and 0<value<2**64 else None

