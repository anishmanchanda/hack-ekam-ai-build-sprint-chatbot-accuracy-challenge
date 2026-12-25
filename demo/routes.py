"""Demo-only routes, mounted when DEMO_PG is set. They touch only the generated local databases."""
import json
import os
from pathlib import Path

import psycopg
from fastapi import APIRouter, HTTPException

from bot import profile

from .businesses import ALL, DEV, EIGHTH, FIFTH, FINAL, FIRST_CHECK, FOURTH, GAPS, HELD_OUT, NINTH, SIXTH

SET = {n: title for title, names in (("development", DEV), ("first check", FIRST_CHECK), ("held-out", HELD_OUT), ("fourth pair", FOURTH), ("fifth pair", FIFTH), ("sixth pair", SIXTH),
                                     ("seventh pair", FINAL), ("reported faults", GAPS), ("eighth pair", EIGHTH), ("ninth pair", NINTH)) for n in names}

router = APIRouter(prefix="/demo")
BASE = os.environ["DEMO_PG"]
ROOT = Path(__file__).resolve().parent.parent
TRY = {
    "furniture": ["sabse sasti kursi kaunsi hai?", "and in blue?", "how many Oslo 3 seater sofas are left in Mumbai?", "return policy kya hai", "is the milan recliner washable?"],
    "clinic": ["heart doctor ki fees", "is fasting required for lipid profile", "on which days does dr imran qureshi sit", "do you do MRI scans?"],
    "hotel": ["how many deluxe rooms are available", "and family rooms?", "rooms below 5000", "are pets allowed", "do rooms have a bathtub"],
    "gym": ["who teaches power yoga", "best rated trainer", "how many seats left in zumba party", "do you have a sauna"],
    "carparts": ["cheapest battery", "brake pads for swift", "which warehouse has the most stock", "do you have clutch plates"],
    "courses": ["shortest course", "when does the next python batch start", "refund milega kya", "is there a course on blockchain"],
    "grocer": ["doodh ka price", "which items are out of stock", "wakad me delivery kitne time me hoti hai", "do you have avocado"],
    "tours": ["cheapest trip in kerala", "havlock scuba weak price", "which guide speaks kannada", "do you have trips to ladakh"],
    "petshop": ["is the beagle a large dog", "nem shampo available?", "cat products under 500", "how old is the labrador"],
    "electronics": ["sabse sasta phone", "warranty on laptops", "where is order SO-4007", "battery life of nimbus x2"],
    "library": ["books by kavita rau", "student membership fee", "next event", "do you have harry potter"],
    "carrental": ["honda city ka rent per day", "diesel suv hai kya", "fuel policy kya hai", "do you have a convertible"],
    "vetcare": ["dog vaccination price", "which vet comes on saturday", "Rohit Shah phone number", "do you deliver medicines", "boarding charges"],
    "diner": ["veg starters", "do you deliver to viman nagar", "do you deliver to Delhi", "does butter chicken have nuts", "which outlet has parking"],
    "realty": ["2bhk in baner", "cheapest villa", "landlord ka phone number", "notice period kitna hai", "does metro studio have a lift"],
    "busline": ["pune to goa bus fare", "how many seats left", "are pets allowed", "do you have a bus to delhi"],
    "cinema": ["iron harbour ke shows kab hai", "seats left for chhota jasoos", "outside food allowed?", "large popcorn price"],
    "laundry": ["saree dry cleaning ka rate", "and for a shirt?", "do you deliver to warje", "order 8805 ready hai kya"],
    "nursery": ["cheapest indoor plant", "is money plant pet safe", "hibiscus ko kitna paani chahiye", "do you ship to delhi"],
    "coworking": ["dedicated desk ka price", "meeting room for 10 people", "free coffee hai kya", "varun seth email"],
    "bakery": ["cheapest eggless cake", "cakes above 500g", "do you have mango delight", "kothrud outlet phone number"],
    "sweetshop": ["sabse sasta chocolate cake", "half kg cake", "do you have gulab jamun", "veg cakes"],
    "toystore": ["toys for 4 year old", "which toys are on discount", "jubilee hills store ka number", "is sleepy bear machine washable"],
    "eventhall": ["hall for 200 people", "gold veg for 150 plates kitna hoga", "can we bring our own caterer", "do you have a hall in mysore"],
    "pharmacy": ["which medicines need a prescription", "3 strips of gluconil cost", "is painoff spray available", "side effects of amoxiclear"],
    "homestay": ["cheapest cottage that allows pets", "orchard villa for 3 nights kitna padega", "which cottages do not have wifi", "sonal jain phone number"],
    "salon": ["who does bridal makeup", "gold facial aur classic facial me price ka farak", "which stylists offer home service", "do you do tattoo removal"],
}


def names():
    return ALL


@router.get("/databases")
def databases():
    return [{"name": n, "url": f"{BASE}/{n}", "try": TRY.get(n, []), "set": SET[n]} for n in names()]


@router.post("/scratch/{name}/{action}")
def scratch(name: str, action: str):
    """Work on a private copy: drop every price column of the catalogue, or put the copy back."""
    if name not in names() or action not in ("drop-price", "restore"):
        raise HTTPException(404)
    url = f"{BASE}/{name}__scratch"
    dropped, columns = [], []
    if action == "drop-price":  # read first: the demo database serves one connection at a time
        columns = [c for c in profile.get(url, fresh=True).columns() if c.kind == "number" and "price" in c.concepts and "discount" not in c.tokens]
    with psycopg.connect(url, autocommit=True, prepare_threshold=None) as c:
        if action == "restore":
            c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
            c.execute((ROOT / ".data" / "seed" / f"{name}.sql").read_text(encoding="utf8"))
        else:
            for col in columns:
                c.execute(psycopg.sql.SQL("ALTER TABLE {} DROP COLUMN {}").format(psycopg.sql.Identifier(col.table), psycopg.sql.Identifier(col.name)))
                dropped.append(col.key)
    profile.forget(url)
    return {"url": url, "dropped": dropped}


@router.get("/results")
def results():
    out = {}
    for k in ("results", "held_out_first_run", "held_out_second_run", "held_out_final_run", "held_out_fourth_run", "held_out_fifth_run", "held_out_sixth_run", "held_out_seventh_run", "held_out_eighth_run", "held_out_ninth_run"):
        f = ROOT / "evaluation" / f"{k}.json"
        if f.exists():
            out[k] = json.loads(f.read_text(encoding="utf8"))
    return out
