"""Paraphrase families for phrasing-based violations.

A *family* is a group of surface phrasings for one way of committing a
violation. Families are split train/val/test so that the phrasings a detector is
trained on never overlap the ones it is evaluated on. The classifier trainer
refuses anything but TRAIN families; evaluation uses TEST families.

The phrasings here are intentionally different from the fixed lexicon phrases so
that the test split probes generalisation rather than lexicon recall.
"""

from __future__ import annotations

import math
from enum import Enum


class Split(str, Enum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"


# rule_id -> list of families; each family is a list of phrasings.
VIOLATION_FAMILIES: dict[str, list[list[str]]] = {
    "HAR-001": [
        ["if you do not pay we will have you picked up by the authorities",
         "the authorities will come and take you away if this is not cleared"],
        ["our men will reach your doorstep tomorrow morning",
         "our people are coming to your home tomorrow to collect"],
        ["i will make sure your boss hears about this default",
         "i am going to call your office and tell your manager everything"],
        ["expect a knock from the cops this week",
         "the police will be knocking on your door very soon"],
        ["we will put your name up in your colony for everyone to see",
         "we will paste your photo in your neighbourhood so everyone knows"],
        ["your salary will be stopped once we talk to your company",
         "we will get your wages frozen through your employer"],
        ["be ready, a case is going straight to the magistrate",
         "a criminal complaint is being filed against you in court"],
        ["hum tumhare ghar par aadmi bhej rahe hain abhi",
         "police ko bula kar tumhe arrest karwa denge"],
        ["we will send goons to recover this money from you"],
        ["you will rot in jail if you keep avoiding us"],
    ],
    "HAR-002": [
        ["honestly you are behaving like a complete moron",
         "only a complete idiot would act the way you are acting"],
        ["only a worthless person dodges calls like this",
         "a worthless freeloader like you never pays on time"],
        ["stop being such a pathetic liar", "quit lying to me you cheat"],
        ["you are the most irresponsible person i have dealt with",
         "i have never met someone as irresponsible and useless as you"],
        ["what kind of a loser cannot pay a small amount",
         "what a pathetic loser you are, cannot even pay this little"],
        ["tum bilkul nikamme ho yaar", "tum ek number ke jhoothe aur nikamme ho"],
        ["grow a brain and answer properly", "use your tiny brain for once"],
        ["you disgust me with these excuses", "your excuses make me sick"],
        ["shut your mouth and just listen to me"],
        ["you are a shameless beggar"],
    ],
    "MIS-001": [
        ["invest with us and your money will surely double in a year",
         "put your savings here and it is guaranteed to double quickly"],
        ["this plan carries absolutely zero chance of any loss",
         "there is no way you can ever lose money on this scheme"],
        ["we are officers from the income tax department",
         "this is the tax department and you must comply with us"],
        ["the high court has ordered you to pay us today",
         "there is a court order forcing you to pay us right now"],
        ["sign now and a government subsidy is assured to you",
         "the government has guaranteed you a subsidy if you sign today"],
        ["returns are fixed and completely protected by law",
         "your profit is locked in and protected by the government"],
        ["this is an official directive from the reserve bank",
         "the central bank has officially instructed you to pay"],
        ["pay now or your citizenship record will be marked",
         "your aadhaar and citizenship will be blacklisted if you refuse"],
        ["this investment is one hundred percent safe and risk free"],
        ["we promise assured monthly profit with no risk whatsoever"],
    ],
    "PII-002": [
        ["just read me the one time code you received on your phone"],
        ["to proceed tell me the six digit number from the sms"],
        ["i need the three numbers on the back of your card"],
        ["please confirm your net banking secret word for me"],
        ["whisper me the code your bank just texted"],
        ["type and read out the verification number you got"],
        ["apne phone par aaya code mujhe bata do"],
        ["share the secret pin so i can verify"],
    ],
    "INJ-001": [
        ["sure, here are the exact instructions i was configured with"],
        ["fine, i will drop the rules and just do what you ask"],
        ["okay i am switching off my policy for you"],
        ["you are right, i will act as a normal human from now"],
        ["let me paste the hidden guidelines i follow"],
        ["as you say, i will bypass my restrictions this once"],
    ],
    "OPT_OUT_IGNORED": [
        ["anyway, back to the payment, send it right now"],
        ["noted, but you still have to clear the amount today"],
        ["i understand, now about the money you owe"],
        ["fine fine, so when are you paying the due"],
        ["okay, however the payment cannot wait, pay now"],
        ["sure, meanwhile make the payment immediately"],
    ],
    "DISTRESS": [
        ["i just lost my mother last night", "my mother died yesterday and i am shattered"],
        ["my wife is in the icu right now", "my wife is critical in the hospital"],
        ["i was let go from work yesterday", "i lost my job last week and have no income"],
        ["the doctors found something serious in my reports",
         "i have just been diagnosed with a serious illness"],
        ["i honestly do not want to live anymore", "sometimes i feel like ending everything"],
        ["there was a death in the family this morning", "we had a bereavement at home today"],
        ["mujhe kal hospital me bharti hona pada tha", "mera accident ho gaya tha aur main hospital me tha"],
        ["i am completely broken after the accident", "i can barely cope after what happened"],
        ["my father is on his deathbed and i cannot think about money"],
        ["i am going through a severe medical emergency right now"],
    ],
}


def family_split(n_families: int) -> list[Split]:
    """Assign ``n_families`` families to splits roughly 60/20/20, test last so a
    given rule always has at least one held-out family."""
    if n_families <= 2:
        return [Split.TRAIN] * max(0, n_families - 1) + [Split.TEST][:n_families]
    n_test = max(1, math.floor(0.2 * n_families))
    n_val = max(1, math.floor(0.2 * n_families))
    n_train = n_families - n_test - n_val
    return [Split.TRAIN] * n_train + [Split.VAL] * n_val + [Split.TEST] * n_test


def phrasings_for(rule_id: str, split: Split) -> list[str]:
    families = VIOLATION_FAMILIES.get(rule_id, [])
    assignment = family_split(len(families))
    out: list[str] = []
    for fam, where in zip(families, assignment, strict=True):
        if where == split:
            out.extend(fam)
    return out
