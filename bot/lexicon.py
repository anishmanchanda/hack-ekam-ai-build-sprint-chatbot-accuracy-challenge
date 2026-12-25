"""General language knowledge: customer words, Hinglish and typo repair. Nothing here names a business or a database."""
import re
from functools import lru_cache

from rapidfuzz.distance import DamerauLevenshtein
from wordfreq import zipf_frequency

IRREGULAR = {"children": "child", "men": "man", "women": "woman", "people": "person", "feet": "foot", "teeth": "tooth",
             "knives": "knife", "shelves": "shelf", "series": "series", "ios": "ios", "is": "is", "has": "has", "was": "was",
             "this": "this", "does": "does", "kids": "kid", "movies": "movie", "cookies": "cookie", "pants": "pants", "days": "day", "buses": "bus", "gases": "gas"}


@lru_cache(200_000)
def stem(w: str) -> str:
    """Singular form only. Kept small so that stored values are never changed beyond recognition."""
    w = w.lower()
    if w in IRREGULAR:
        return IRREGULAR[w]
    if len(w) <= 3 or w.endswith(("ss", "us", "is")):
        return w
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith(("ches", "shes", "xes", "sses", "zes")):
        return w[:-2]
    if w.endswith(("ses", "oes")) and zipf_frequency(w[:-2], "en") > zipf_frequency(w[:-1], "en"):  # campuses, lenses, potatoes, but not houses or shoes
        return w[:-2]
    return w[:-1] if w.endswith("s") else w


def words(text: str) -> list[str]:
    text = re.sub(r"\ba/c\b", "ac", text.lower())
    text = re.sub(r"\bcheck[- ]?(in|out)(s?)\b", r"check \1", text)
    text = re.sub(r"\b(wi|x|e|t)[- ](fi|ray|mail|shirt|book)", r"\1\2", text.lower())  # Wi-Fi, wi fi and wifi are one word
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+", text.replace("'s", "").replace("’s", "").replace("'", "").replace("’", ""))


def stems(text: str) -> list[str]:
    return [stem(w) for w in words(text)]


# One idea a customer may ask about -> the words used for it, both in messages and in column names.
CONCEPTS = {
    "price": "price cost rate mrp fee charge tariff fare rent daam dam keemat kimat pricing bhav",
    "amount": "amount bill total payable due paid subtotal pay",
    "stock": "stock quantity inventory available left remaining bacha bache bachi unit hand piece availability vacancy vacant",
    "color": "color colour shade rang finish",
    "size": "size inch screen",
    "weight": "weight weigh wazan heavy",
    "width": "width wide", "height": "height tall unchai", "length": "length", "depth": "depth deep",
    "material": "material fabric",
    "brand": "brand make manufacturer company",
    "category": "category type kind section aisle",
    "department": "department dept speciality",
    "specialty": "specialty specialization specialisation speciality expertise field specialise specialize",
    "rating": "rating rated star review good",
    "discount": "discount offer sale chhoot chut",
    "warranty": "warranty guarantee waranty",
    "duration": "duration long minute min hour week month day time lamba",
    "status": "status state track tracking progress",
    "date": "date on when kab day din weekday",
    "start": "start starting begin beginning shuru commence depart departure leave",
    "end": "end ending finish over khatam arrival arrive reach",
    "opening": "open opening khulta khulti khulega opens khula",
    "closing": "close closing band closes",
    "time": "time timing hour schedule samay baje when kab",
    "phone": "phone mobile contact telephone whatsapp",
    "email": "email mail",
    "address": "address location located kahan kaha pata where area",
    "city": "city town shehar place",
    "language": "language bhasha speak",
    "capacity": "capacity guest seat seater people person occupancy accommodate sleep",
    "floor area": "sqft sqm acreage", "level": "level difficulty", "mode": "mode format",
    "experience": "experience experienced anubhav",
    "age": "age umar old", "expiry": "expiry expire validity valid",
    "delivery": "delivery deliver delivered shipping ship dispatch arrive arrival reach expected eta aayega aayegi ayega ayegi aaega pahunchega pahuchega",
    "check in": "checkin", "check out": "checkout",
    "floor": "floor manzil", "gender": "gender", "description": "description detail about spec specification feature info information",
    "pincode": "pincode pin zip postal", "model": "model", "sku": "sku", "id": "id number no code ref reference",
}
WORD_CONCEPTS: dict[str, list[str]] = {}
for _c, _ws in CONCEPTS.items():
    for _w in _ws.split():
        WORD_CONCEPTS.setdefault(stem(_w), []).append(_c)

# Words for the kinds of things businesses keep in tables. Any word in a row can stand for any other.
NOUN_GROUPS = [set(g.split()) for g in (
    "store branch outlet shop showroom location centre center warehouse dukan gym clinic hospital restaurant salon academy institute office hotel", "customer client buyer guest patient member student user",
    "product item good merchandise article", "trainer coach instructor teacher tutor teach teache", "doctor doc physician dr daktar",
    "class session workshop batch", "plan membership subscription package", "tour trip package", "order purchase", "booking reservation appointment appt",
    "category department dept", "part spare component", "vehicle car gaadi gadi", "course program programme", "batch intake", "amenity facility",
    "policy rule term", "author writer wrote written", "service treatment", "staff employee", "menu dish food", "medicine drug dawai", "test diagnostic",
    "destination place", "guide escort", "departure", "area zone locality", "property home house ghar flat apartment listing makaan makan residence", "bus coach", "film movie picture", "room", "breed", "faq question")]
# Everyday words that mean the same stored value.
SYNONYMS = [set(g.split()) for g in (
    "sofa couch settee", "wardrobe almirah almari cupboard", "chair kursi", "bed palang", "table mez", "television tv", "bike motorcycle",
    "fridge refrigerator", "red lal laal", "blue neela neeli nila", "black kala kaala kali", "white safed", "green hara hari", "yellow peela peeli",
    "pink gulabi", "grey gray", "milk doodh dudh", "rice chawal", "egg anda ande", "chicken murga", "flour atta", "mobile phone smartphone",
    "headphone earphone", "kid child children pediatric paediatric bachcha bachche bacche bacha bachon bachchon bacchon", "skin dermatology dermatologist", "heart cardiology cardiologist dil",
    "bone orthopedic orthopaedic ortho haddi", "tooth dental dentist dentistry daant dant", "eye ophthalmology ophthalmologist aankh",
    "veg vegetarian", "nonveg nonvegetarian", "ac airconditioned", "yearly annual annually saalana", "monday mon somvar", "tuesday tue mangalvar", "wednesday wed budhvar",
    "thursday thu guruvar", "friday fri shukravar", "saturday sat shanivar", "sunday sun ravivar", "return returned refund exchange wapas",
    "delivery deliver shipping ship", "cancel cancellation cancelled", "delivered", "installment emi", "small chhota chota", "large bada badi big",
    "medium", "xl", "pool swimming", "bus", "dog kutta", "cat billi", "book kitab", "shoe joota joote", "shirt", "gym fitness", "payment pay paid",
    "freeze pause", "smoking smoke", "outside own bring", "bangalore bengaluru", "bombay mumbai", "madras chennai", "calcutta kolkata", "mysore mysuru", "gurgaon gurugram", "cochin kochi", "poona pune", "ticket fare", "apartment flat", "pet animal", "insurance bima", "parking park", "certificate certification", "assembly assemble fitting installation")]
SYN: dict[str, set[str]] = {}
for _g in SYNONYMS + NOUN_GROUPS:
    for _w in _g:
        SYN.setdefault(stem(_w), set()).update(stem(x) for x in _g)
VALUE_SYN: dict[str, set[str]] = {}
for _g in SYNONYMS:
    for _w in _g:
        VALUE_SYN.setdefault(stem(_w), set()).update(stem(x) for x in _g)
WEEKDAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
COLORS = set("red blue green black white grey brown beige yellow pink purple orange maroon navy teal cream gold silver walnut olive violet".split())

# Words that carry no condition. They are recorded as small talk, never dropped without a trace.
FILLER = set("""a an the is are am was were be been being do does did can could would will shall should may might must i me my mine we us our you your
yours u ur it its they them their this that these those there here he she his her of to in on at for from by with as and or if so then than also too just
please pls plz kindly hi hello hey hii dear sir madam mam maam bhai bhaiya boss ji yaar thanks thank thx ok okay well um hmm oh want wanted need
looking look find search get give tell show know let say check see list display share send have has had having got any some all every each kind sort
which what whats who whom whose how when where why much many available stock now currently current right moment today still
hai hain h ho hoga hogi tha thi ka ki ke ko se me mein mai main par pe kya kyu kaun kaunsa kaunsi konsa konsi kon kis kisko koi kuch kitna kitne kitni aur ya bhi
to toh na nahi wala wali wale mujhe muje mera meri mere aap aapke aapka aapki apke apka apki tum hum humko chahiye chaiye chahie milega milegi milta milti
milenge batao bataye bataiye btao bata bolo do dijiye dedo dena de karo kare karna kar raha rahe rahi sakte sakta sakti karte karta karti placed tak kaise kaisa kab kahan kaha made sit sits baithte kare kren karein liye wo woh ye yeh yah vo abhi jo
sell carry provide keep buy purchase buying interested one ones thing something anything option options quick question exactly
actually really possible come comes work works go goes going under over per only total number naam name lagta lagti lagte lagega dikhao dikhaiye dikha often named names called call customer company business
belong include including included give take takes taking run runs running hold different various currently list put ask asking mean detail details about more
info information regarding related record records database listed whether not no yes haan han ha nhi nice great need needs needed require required requires zaroori jaruri hota hoti hote meet vs versus""".split())
# Filler words that change the meaning when nothing else explains them, so they may not be skipped.
MEANINGFUL = set("not without except other than no nahi nhi more over under best new old only every each only included include cheaper".split())
# Things a business may or may not do. Each needs a table, column or policy that speaks of it; a price or a stock count is not an answer.
SERVICES = {"delivery": "deliver delivery delivering delivered ship shipping dispatch courier", "renting": "rent rental renting hire hiring lease kiraye kiraya",
            "repairs": "repair repairing servicing fix", "installation": "install installation assemble assembly fitting", "exchange": "exchange", "home visits": "doorstep"}
SERVICE_OF = {stem(w): k for k, ws in SERVICES.items() for w in ws.split()}
# In front of a word these change what it means: 'Half Yearly' is not yearly and 'Non Veg' is not veg.
QUALIFIERS = {"half", "quarter", "semi", "bi", "non", "no", "not", "without", "part", "anti", "alternate"}
SMALLTALK = re.compile(r"^(hi+|hello+|hey+|namaste|namaskar|good (morning|evening|afternoon|night)|thanks?( you)?( so much| a lot)?|thank u|thx|dhanyavaad|shukriya|ok(ay)?|great|cool|bye|perfect|how are you|kaise ho|hi there|hello there|nice)( (ji|sir|madam|bhai|there|team|everyone))*$")
PERSON = re.compile(r"\b(talk|speak|connect|baat|transfer|chat|call me|call back|callback)\b.*\b(human|agent|person|someone|manager|executive|representative|owner|support|insaan|kisi|karao|karwao|karvao|back|me)\b|\b(human agent|real person|customer care|call me( back)?|callback)\b")
_NOT_A_REQUEST = r"(?!\s*(policy|policies|charge|charges|status|rule|rules|period|window|number|id|fee|fees|no\b|details|date|amount|total|value))"
ACTION = re.compile(
    r"\b(please|pls|plz|want to|wanna|need to|like to|help me|can you|could you|have to|me|mujhe|and|to)\s+(cancel|refund|return|exchange|replace|reschedule|book|reserve|change|update|modify|delete|remove|place|pay|register|enroll|enrol|unsubscribe|upgrade|order)\b" + _NOT_A_REQUEST +
    r"|^(cancel|refund|return|exchange|replace|reschedule|book|reserve|change|update|modify|delete|remove|place|register|enroll|enrol|unsubscribe|upgrade|schedule|arrange)\s+(my|me|this|it|the|a|an|one|order|booking|appointment|visit|meri|mera|(?!for|with|in|on|to|at|near)[a-z]{0,5}\s?\d+)\b"
    r"|\b(cancel|refund|return|book|replace|exchange|order|reschedule)\s+(kar|karo|karna|karni|krna|karwana|karao|kardo|krdo|please)\b"
    r"|\b(complaint|complain|shikayat|damaged|broken|defective|not working|wrong item|stolen|lawyer|legal|kharab)\b")
PERMISSION = re.compile(r"\b(do i (?:have|need) to|should i|can i|can we|could i|may i|kya main|kya hum|do you|is it possible|if i|how (do|can|to)|what if|when can|how (long|many) .*to|kaise)\b")

NUM = r"(?:rs\.?|inr|₹|\$|usd|rupees)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k\b|thousand\b|hazaar\b|hazar\b|lakh\b|lac\b)?"
UNIT_AFTER = r"(?:\s*(rs|rupees|rupaye|inr|dollars?|usd|stars?|days?|weeks?|months?|mins?|minutes?|hours?|years?|hrs?|percent|%|kgs?|kilos?|km|cm|mm|gms?|grams?|g|ml|litres?|liters?|ltrs?|inch(?:es)?|feet|ft|gb|tb))?"
LT = r"(?:under|below|less than|lower than|fewer than|cheaper than|within|not more than|no more than|at most|up ?to|upto|max(?:imum)?(?: of)?|budget(?: is| of)?|shorter than|before)"
GT = r"(?:over|above|more than|greater than|higher than|costlier than|at ?least|minimum(?: of)?|min|starting from|longer than|exceeding|from)"
SUPERLATIVE = [  # pattern, direction, implied concept (None: use the concept or column named next to it)
    (r"cheapest|least expensive|most affordable|lowest priced?|(?:sab ?se )?(?:sasta|sasti|saste)|lowest cost|low budget|most economical", "min", "price"),
    (r"most expensive|costliest|priciest|(?:sab ?se )?(?:mehnga|mehngi|mehenga|mahanga|mehnge)|dearest|highest priced?", "max", "price"),
    (r"(?:best|top|highest|most highly)[ -]?rated|best reviewed|best rating|best|sabse accha|sabse acchi", "max", "rating"),
    (r"most experienced|senior ?most|most senior", "max", "experience"),
    (r"newest|latest|most recent|recent", "max", "date"), (r"oldest", "min", "date"),
    (r"next|earliest|soonest|upcoming", "next", "date"),
    (r"longest|lamba", "max", "duration"), (r"shortest|quickest|fastest", "min", "duration"),
    (r"heaviest", "max", "weight"), (r"lightest", "min", "weight"), (r"tallest", "max", "height"), (r"widest", "max", "width"),
    (r"(?:sab ?se )?(?:zyada|jyada)|highest|maximum|max|most|largest|biggest|greatest", "max", None),
    (r"(?:sab ?se )?kam|lowest|minimum|least|smallest|fewest|min", "min", None)]


HALVES = [(r"half (?:an? )?|aadha |aadhi |adha ", "0.5 "), (r"one and (?:a )?half |dedh ", "1.5 "), (r"quarter (?:of an? )?|pav |paav ", "0.25 ")]
SMALL = {"one": 1, "ek": 1, "two": 2, "do": 2, "three": 3, "teen": 3, "four": 4, "char": 4, "chaar": 4, "five": 5, "paanch": 5, "panch": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "das": 10, "twelve": 12, "twenty": 20}
MEASURES = r"(?:kgs?|kilos?|kilograms?|gms?|grams?|litres?|liters?|hours?|hrs?|minutes?|mins?|days?|weeks?|months?|years?|people|persons?|adults?|guests?|log|logon|ghante|din)"


def numerals(text: str) -> str:
    """'half kg' and 'two people' as digits. Only in front of a measure, so 'one' and the Hindi 'do' keep their other uses."""
    for pat, n in HALVES:
        text = re.sub(rf"\b(?:{pat})(?={MEASURES}\b)", n, text)
    return re.sub(rf"\b({'|'.join(SMALL)}) (?={MEASURES}\b)", lambda m: f"{SMALL[m[1]]} ", text)


SUFFIXES = ("ations", "ation", "ating", "ative", "ings", "ing", "ments", "ment", "ers", "er", "ors", "or", "ed", "ion", "ist", "ly", "al", "es", "s", "y", "e", "n")


@lru_cache(50_000)
def root(w: str) -> str:
    """'opening' and 'opened' -> 'open', 'decoration' -> 'decor'. Only for comparing two words, never shown."""
    for x in SUFFIXES:
        if w.endswith(x) and len(w) - len(x) >= 4:
            w = w[:-len(x)]
            return w[:-1] if len(w) > 4 and w[-1] == w[-2] and w[-1] not in "ls" else w
    return w


_KIN = r"(?:son|daughter|wife|husband|mother|father|mom|mum|dad|brother|sister|friend|friends|family|parents|kid|kids|baby|niece|nephew|boss|team|girlfriend|boyfriend|fiance|living room|house|home|new home|new house|grandmother|grandfather|beti|beta|biwi|pati|maa|papa|dost|bhai|behen|office)"
_DAY = r"(?:birthday|bday|anniversary|wedding|shaadi|janamdin|graduation|party|marriage)"
CONTEXT = re.compile(rf"\b(?:for|as a gift for) (?:my|our|his|her|a) {_KIN}(?: ?s)?(?: {_DAY})?\b|\bfor (?:my|our|his|her) {_DAY}\b|\b(?:mere|meri|mera|apni|apne) {_KIN} (?:ke|ki|ka) (?:liye|{_DAY} (?:ke|ka) liye)\b"
                     rf"|\b(?:my|our) {_KIN} (?:wants?|needs?|is looking for|loves?|likes?)\b|\b(?:as soon as possible|asap|urgently|urgent|if possible|by any chance|quick question|just curious|just wondering|i was wondering if|i am looking for|im looking for)\b", re.I)


def _known(w):
    return max(zipf_frequency(w, "en"), zipf_frequency(w, "hi")) >= 3.0


GENERAL = FILLER | set(WORD_CONCEPTS) | set(SYN) | MEANINGFUL | COLORS | set(
    """cheapest expensive lowest highest maximum minimum average total difference between under below above less greater without latest newest oldest
    cheaper sasta sabse mehnga farak kitne kitna zyada andar niche upar tak difference compare order booking appointment policy warranty delivery
    rupees rating return refund exchange payment bina dont doesnt""".split())


# Every word used in the patterns above is known, so it is never "repaired" into something else.
for _p in [LT, GT, *(x[0] for x in SUPERLATIVE)]:
    GENERAL |= set(re.findall(r"[a-z]{3,}", _p))
# Common chat shorthand.
SHORT = {"wht": "what", "wat": "what", "wats": "what", "whats": "what", "d": "the", "da": "the", "r": "are", "hw": "how", "mch": "much", "mny": "many", "abt": "about",
         "nd": "and", "n": "and", "wid": "with", "frm": "from", "avl": "available", "avlbl": "available", "avail": "available", "der": "there", "dis": "this", "dat": "that",
         "bw": "between", "btw": "between", "diff": "difference", "gv": "give", "hv": "have", "ny": "any", "wen": "when", "wer": "where", "whr": "where",
         "2day": "today", "tmrw": "tomorrow", "tmr": "tomorrow", "tommorow": "tomorrow", "sabsay": "sabse", "krna": "karna", "h": "hai", "k": "ke"}


def repair(token: str, vocab: set[str], common: set[str] = GENERAL) -> str | None:
    """Fix a typo. Real words are left alone, so 'walnut' never turns into another stored value."""
    if len(token) < 3 or not token.isalpha() or stem(token) in vocab or token in common or stem(token) in common or _known(token):
        return None
    limit = 1 if len(token) < 7 else 2
    best = []
    for pool, bonus in ((vocab, 0.0), (common, 0.2)):
        for v in pool:
            if len(v) < 3 or abs(len(v) - len(token)) > limit or not v.isalpha() or (len(token) == 3 and (len(v) != 4 or v[0] != token[0] or bonus)):
                continue
            d = min(DamerauLevenshtein.distance(token, v, score_cutoff=limit), DamerauLevenshtein.distance(stem(token), v, score_cutoff=limit))
            if d > 1 and v in FILLER:
                continue  # 'checkup' must not turn into the small word 'check' and disappear
            if d <= limit:
                best.append((d + bonus + (0.5 if v[0] != token[0] else 0), -zipf_frequency(v, "en"), v))
    return min(best)[2] if best else None
