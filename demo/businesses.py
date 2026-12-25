"""Generated sample businesses. Every row is invented by this script with a fixed random seed.

Each database uses its own naming style on purpose. Some leave out foreign keys, some store numbers
or dates as text, because data loaded from spreadsheets often looks like that.
DEV databases were used while building the bot. FIRST_CHECK databases were
unseen for the first held-out run and then used for fixes. HELD_OUT databases were written after that.
The later pairs follow the same pattern. GAPS databases reproduce faults a reviewer reported.
"""
import datetime as dt
import random
from pathlib import Path

DEV = ["furniture", "clinic", "hotel", "gym", "carparts", "courses", "grocer"]
FIRST_CHECK = ["tours", "petshop", "electronics", "salon"]
HELD_OUT = ["library", "carrental"]
FOURTH = ["vetcare", "diner"]  # written after the follow-up, privacy and delivery fixes; first run saved in evaluation/held_out_fourth_run.json
FIFTH = ["realty", "busline"]  # written after the fourth pair was fixed; first run saved in evaluation/held_out_fifth_run.json
SIXTH = ["cinema", "laundry"]  # written after the fifth pair was fixed; first run saved in evaluation/held_out_sixth_run.json
FINAL = ["nursery", "coworking"]  # written last; first run saved in evaluation/held_out_seventh_run.json
NINTH = ["pharmacy", "homestay"]  # written after the eighth pair was fixed; first run saved in evaluation/held_out_ninth_run.json
EIGHTH = ["toystore", "eventhall"]  # written after the reported faults were fixed; first run saved in evaluation/held_out_eighth_run.json
GAPS = ["bakery", "sweetshop"]  # built to reproduce faults a reviewer reported: paise, grams, yes/no flags, withdrawn items and a generic noun inside names
FIRST = "Aarav Diya Kabir Meera Rohan Isha Vikram Anaya Nikhil Tara Farhan Zoya Dev Leela Arjun Sana".split()
LAST = "Sharma Iyer Khan Reddy Das Mehta Nair Gill Bose Patil Joshi Rao".split()


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def table(name, cols, rows):
    out = f"CREATE TABLE {name} ({cols});\n"
    if rows:
        out += f"INSERT INTO {name} VALUES\n" + ",\n".join("(" + ", ".join(map(lit, r)) + ")" for r in rows) + ";\n"
    return out


def people(r, n):
    names = [f"{a} {b}" for a in FIRST for b in LAST]
    return r.sample(names, n)


def furniture(r):
    cats = [(1, "Sofas"), (2, "Beds"), (3, "Dining Tables"), (4, "Chairs"), (5, "Wardrobes")]
    prods, variants, stock = [], [], []
    base = [("Oslo 3 Seater Sofa", 1, "Fabric", 42999, 36), ("Oslo 2 Seater Sofa", 1, "Fabric", 31999, 36),
            ("Milan Recliner", 1, "Leather", 58500, 24), ("Jaipur Divan", 1, "Cotton", 18750, 12),
            ("Bergen Queen Bed", 2, "Engineered Wood", 27400, 24), ("Bergen King Bed", 2, "Engineered Wood", 33900, 24),
            ("Coorg Teak Bed", 2, "Teak", 61200, 60), ("Verona Dining Set", 3, "Sheesham", 45600, 36),
            ("Compact Folding Table", 3, "Metal", 8900, 12), ("Nordic Study Chair", 4, "Mesh", 6450, 12),
            ("Ergo Pro Chair", 4, "Mesh", 14990, 36), ("Kerala Rocking Chair", 4, "Teak", 12300, 24),
            ("Metro 2 Door Wardrobe", 5, "Engineered Wood", 19800, 12), ("Metro 4 Door Wardrobe", 5, "Engineered Wood", 34500, 24)]
    stores = [(1, "Andheri Showroom", "Mumbai", "14 Link Road, Andheri West", "10:00", "21:00"),
              (2, "Indiranagar Studio", "Bengaluru", "221 100 Feet Road, Indiranagar", "10:30", "20:30"),
              (3, "Baner Outlet", "Pune", "7 Baner Main Road", "11:00", "21:00")]
    vid = 0
    for i, (n, c, m, p, w) in enumerate(base, 1):
        prods.append((i, n, c, m, p, w))
        for col in r.sample(["Blue", "Grey", "Beige", "Walnut", "Black", "Green"], 3):
            vid += 1
            variants.append((vid, i, col, f"FN-{i:02d}-{col.upper()}"))
            for s in stores:
                if r.random() < 0.8:
                    stock.append((len(stock) + 1, vid, s[0], r.choice([0, 0, 1, 2, 3, 4, 6, 8, 11])))
    cust = [(i, n, f"user{i}@example.com", f"90000{i:05d}") for i, n in enumerate(people(r, 20), 1)]
    orders, items = [], []
    for i in range(1, 41):
        d = dt.date(2026, 10, 1) + dt.timedelta(days=r.randrange(80))
        st = r.choice(["Processing", "Shipped", "Delivered", "Cancelled"])
        chosen = r.sample(prods, r.choice([1, 1, 2]))
        tot = 0
        for p in chosen:
            q = r.choice([1, 1, 2, 4])
            tot += q * p[4]
            items.append((len(items) + 1, 1000 + i, p[0], q, p[4]))
        orders.append((1000 + i, r.randint(1, 20), r.randint(1, 3), d, st, tot, d + dt.timedelta(days=r.randint(4, 12))))
    pol = [(1, "Returns", "Unused furniture can be returned within 10 days of delivery. A pickup fee of 499 applies."),
           (2, "Delivery", "Standard delivery is free above 20000. Orders below that are charged 799 for delivery."),
           (3, "Assembly", "Assembly by our carpenter is free for beds and wardrobes. Other items are self assembly."),
           (4, "EMI", "No cost EMI is offered for 6 months on orders above 15000 with major credit cards.")]
    return (table("categories", "id int primary key, name text not null", cats)
            + table("products", "id int primary key, name text not null, category_id int references categories(id), material text, price numeric(10,2), warranty_months int", prods)
            + table("product_variants", "id int primary key, product_id int references products(id), color text, sku text unique", variants)
            + table("stores", "id int primary key, name text, city text, address text, opening_time time, closing_time time", stores)
            + table("inventory", "id int primary key, variant_id int references product_variants(id), store_id int references stores(id), quantity int", stock)
            + table("customers", "id int primary key, full_name text, email text, phone text", cust)
            + table("orders", "id int primary key, customer_id int references customers(id), store_id int references stores(id), order_date date, status text, total_amount numeric(10,2), expected_delivery date", orders)
            + table("order_items", "id int primary key, order_id int references orders(id), product_id int references products(id), quantity int, unit_price numeric(10,2)", items)
            + table("policies", "id int primary key, topic text, details text", pol))


def clinic(r):  # no declared foreign keys; abbreviations in names
    dept = [("D1", "Cardiology", 2), ("D2", "Dermatology", 1), ("D3", "Pediatrics", 1), ("D4", "Orthopedics", 3), ("D5", "Dentistry", 0)]
    docs = [(1, "Dr. Asha Menon", "D1", 1200, 18, "English, Malayalam"), (2, "Dr. Rahul Bedi", "D1", 1500, 25, "Hindi, English"),
            (3, "Dr. Sneha Kulkarni", "D2", 800, 9, "Marathi, English"), (4, "Dr. Imran Qureshi", "D3", 700, 12, "Hindi, Urdu"),
            (5, "Dr. Pooja Shetty", "D3", 900, 15, "Kannada, English"), (6, "Dr. Karan Vohra", "D4", 1100, 20, "Punjabi, Hindi"),
            (7, "Dr. Nisha Pillai", "D5", 600, 7, "Malayalam, English")]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    sched = []
    for d in docs:
        for day in sorted(r.sample(days, 3), key=days.index):
            st = r.choice([9, 10, 14, 17])
            sched.append((len(sched) + 1, d[0], day, f"{st:02d}:00", f"{st+3:02d}:00", r.randint(0, 9)))
    tests = [(1, "Complete Blood Count", 350, 6, False), (2, "Lipid Profile", 650, 12, True), (3, "Thyroid Panel", 550, 24, False),
             (4, "HbA1c", 480, 12, False), (5, "Vitamin D", 1400, 48, False), (6, "Fasting Blood Sugar", 120, 4, True), (7, "Knee X-Ray", 700, 2, False)]
    pats = [(i, n, r.randint(4, 80), f"80000{i:05d}") for i, n in enumerate(people(r, 25), 1)]
    appts = [(5000 + i, r.randint(1, 25), r.randint(1, 7), dt.date(2026, 12, 1) + dt.timedelta(days=r.randrange(45)),
              r.choice(["Booked", "Completed", "Cancelled", "No Show"])) for i in range(1, 51)]
    faq = [(1, "Do you accept insurance?", "We accept Star Health and HDFC Ergo cashless insurance. Other insurers are on reimbursement."),
           (2, "Is parking available?", "Free parking is available in the basement for two hours."),
           (3, "What should I bring for a first visit?", "Please bring a photo ID, past prescriptions and recent test reports.")]
    return (table("dept", "dept_code text, dept_name text, floor int", dept)
            + table("doctors", "doc_id int, doc_name text, dept_code text, consult_fee_inr int, experience_years int, languages text", docs)
            + table("doc_schedule", "slot_id int, doc_id int, day_of_week text, start_time text, end_time text, open_slots int", sched)
            + table("lab_tests", "test_id int, test_name text, cost_inr int, report_hours int, fasting_required boolean", tests)
            + table("patients", "patient_id int, patient_name text, age int, mobile text", pats)
            + table("appointments", "appt_id int, patient_id int, doc_id int, appt_date date, appt_status text", appts)
            + table("faqs", "faq_id int, question text, answer text", faq))


def hotel(r):  # camel case, quoted names, prices as text
    types = [(1, "Standard", "₹3,200", 2, "Queen", False), (2, "Deluxe", "₹4,800", 3, "King", False),
             (3, "Lake View Suite", "₹9,500", 4, "King", True), (4, "Family Room", "₹7,100", 5, "Twin", False)]
    rooms = []
    for t, n in ((1, 8), (2, 6), (3, 2), (4, 3)):
        for _ in range(n):
            i = len(rooms) + 1
            rooms.append((100 * (1 + (i - 1) // 5) + (i - 1) % 5 + 1, t, 1 + (i - 1) // 5, r.choice(["Available", "Available", "Occupied", "Maintenance"])))
    am = [(1, "Swimming Pool", "06:00", "20:00", 0), (2, "Spa", "10:00", "19:00", 1800), (3, "Gym", "05:30", "22:00", 0),
          (4, "Breakfast Buffet", "07:00", "10:30", 450), (5, "Airport Transfer", "00:00", "23:59", 1200)]
    guests = [(i, n, f"guest{i}@example.com") for i, n in enumerate(people(r, 18), 1)]
    book = []
    for i in range(1, 31):
        a = dt.date(2026, 12, 10) + dt.timedelta(days=r.randrange(30))
        n = r.randint(1, 5)
        t = r.choice(rooms)
        book.append((f"BK{700+i}", r.randint(1, 18), t[0], a, a + dt.timedelta(days=n), r.choice(["Confirmed", "Pending", "Cancelled"]),
                     n * int(types[t[1] - 1][2][1:].replace(",", ""))))
    rules = [("Check-in and check-out", "Check-in starts at 2 PM and check-out is by 11 AM."),
             ("Cancellation", "Free cancellation up to 48 hours before arrival. Later cancellations are charged one night."),
             ("Pets", "Pets are not allowed in any room."), ("Smoking", "Smoking is allowed only in the garden area.")]
    return (table('"RoomTypes"', '"RoomTypeID" int primary key, "TypeName" text, "NightlyRate" text, "MaxGuests" int, "BedType" text, "HasBalcony" boolean', types)
            + table('"Rooms"', '"RoomNumber" int primary key, "RoomTypeID" int, "Floor" int, "Status" text', rooms)
            + table('"Amenities"', '"AmenityID" int primary key, "AmenityName" text, "OpensAt" time, "ClosesAt" time, "ChargePerPerson" int', am)
            + table('"Guests"', '"GuestID" int primary key, "GuestName" text, "Email" text', guests)
            + table('"Bookings"', '"BookingRef" text primary key, "GuestID" int, "RoomNumber" int, "CheckIn" date, "CheckOut" date, "BookingStatus" text, "AmountDue" int', book)
            + table('"HouseRules"', '"Title" text, "Description" text', rules))


def gym(r):
    br = [(1, "Koramangala", "Bengaluru", "05:30", "23:00"), (2, "Powai", "Mumbai", "06:00", "22:30"), (3, "Salt Lake", "Kolkata", "06:00", "22:00")]
    plans = [(1, "Monthly Basic", 1, 1999, False), (2, "Quarterly Plus", 3, 5299, False), (3, "Half Yearly Plus", 6, 9499, True), (4, "Annual Elite", 12, 16999, True)]
    tr = [(1, "Sahil Arora", 1, "Strength Training", 4.7), (2, "Maria Dsouza", 1, "Yoga", 4.9), (3, "Tenzin Lama", 2, "Kickboxing", 4.5),
          (4, "Ritika Sen", 3, "Zumba", 4.8), (5, "Joel Mathew", 2, "Strength Training", 4.2), (6, "Priya Nanda", 3, "Yoga", 4.6)]
    names = ["Sunrise Yoga", "Power Yoga", "Zumba Party", "Kickboxing Basics", "HIIT Express", "Core Strength", "Evening Zumba", "Pilates Flow"]
    cl = [(i, n, r.choice(tr)[0], r.choice(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]), r.choice(["06:30", "07:30", "18:00", "19:15"]),
           r.choice([45, 60, 75]), r.choice([12, 15, 20]), r.randint(0, 9)) for i, n in enumerate(names, 1)]
    mem = [(i, n, r.randint(1, 4), r.randint(1, 3), dt.date(2026, 1, 1) + dt.timedelta(days=r.randrange(340)), r.choice(["active", "expired", "frozen"]))
           for i, n in enumerate(people(r, 30), 1)]
    info = [("Freeze", "Annual members can freeze their membership for up to 30 days in a year."),
            ("Guest pass", "Each member gets one free guest pass every month."),
            ("Personal training", "Personal training is booked at the front desk and is billed per session.")]
    return (table("branches", "branch_id int primary key, branch_name text, city text, opens time, closes time", br)
            + table("membership_plans", "plan_id int primary key, plan_name text, duration_months int, fee int, includes_personal_training boolean", plans)
            + table("trainers", "trainer_id int primary key, trainer_name text, branch_id int references branches(branch_id), specialty text, rating numeric(2,1)", tr)
            + table("classes", "class_id int primary key, class_name text, trainer_id int references trainers(trainer_id), weekday text, start_time time, duration_mins int, capacity int, seats_left int", cl)
            + table("members", "member_id int primary key, member_name text, plan_id int references membership_plans(plan_id), branch_id int references branches(branch_id), joined_on date, member_status text", mem)
            + table("club_info", "heading text, body text", info))


def carparts(r):  # joins by part number text, stock kept per warehouse, price as text
    kinds = {"Brake Pad": (900, 3200), "Oil Filter": (180, 650), "Air Filter": (250, 900), "Headlight": (1500, 7800), "Wiper Blade": (200, 700), "Battery": (3800, 9200)}
    parts, stk, fits = [], [], []
    models = [("Swift", "Maruti"), ("Baleno", "Maruti"), ("Creta", "Hyundai"), ("i20", "Hyundai"), ("Nexon", "Tata"), ("City", "Honda")]
    veh = [(i, b, m) for i, (m, b) in enumerate(models, 1)]
    for k, (lo, hi) in kinds.items():
        for b in r.sample(["Bosch", "Valeo", "Exide", "Minda", "Denso"], 3):
            pn = f"{k[:2].upper()}{r.randint(1000, 9999)}"
            parts.append((pn, f"{b} {k}", b, k, f"{r.randrange(lo, hi, 10)}.00", r.choice([6, 12, 24])))
            for w in ("Chennai", "Delhi", "Nagpur"):
                stk.append((pn, w, r.choice([0, 0, 3, 5, 12, 20])))
            for v in r.sample(veh, 3):
                fits.append((pn, v[0]))
    notes = [("Warranty claims", "Bring the part and the invoice to any warehouse. Claims are checked within 5 working days."),
             ("Bulk orders", "Garages buying more than 20 units get a trade price on request.")]
    return (table("parts", "part_no text, part_name text, brand text, part_type text, mrp text, warranty_months int", parts)
            + table("stock_levels", "part_no text, warehouse text, qty_on_hand int", stk)
            + table("vehicles", "vehicle_id int, make text, model text", veh)
            + table("part_fitment", "part_no text, vehicle_id int", fits)
            + table("help_topics", "topic text, content text", notes))


def courses(r):  # dates as DD/MM/YYYY text
    ins = [(1, "Neel Banerjee", "Data Science"), (2, "Shruti Rao", "Design"), (3, "Omkar Jadhav", "Web Development"), (4, "Lydia Thomas", "Marketing")]
    cs = [(1, "Python for Beginners", 1, "Beginner", 6, 7500, "Online"), (2, "Machine Learning Foundations", 1, "Intermediate", 12, 24000, "Online"),
          (3, "UI Design Essentials", 2, "Beginner", 8, 14500, "Offline"), (4, "Advanced Figma", 2, "Advanced", 4, 9900, "Online"),
          (5, "Full Stack Web Development", 3, "Intermediate", 24, 48000, "Hybrid"), (6, "React in Practice", 3, "Advanced", 6, 13500, "Online"),
          (7, "Digital Marketing", 4, "Beginner", 10, 17000, "Offline")]
    ba = []
    for c in cs:
        for _ in range(2):
            d = dt.date(2027, 1, 4) + dt.timedelta(days=7 * r.randrange(12))
            ba.append((len(ba) + 1, c[0], d.strftime("%d/%m/%Y"), r.choice(["Morning", "Evening", "Weekend"]), r.randint(0, 18)))
    fq = [(1, "refund", "Full refund if you withdraw 7 days before the batch starts. No refund after the batch has started."),
          (2, "certificate", "A certificate is issued to learners who complete 80 percent of the assignments."),
          (3, "installments", "Fees above 10000 can be paid in 3 monthly installments.")]
    return (table("instructor", "instructor_id int primary key, name varchar(80), field varchar(80)", ins)
            + table("course", "course_id int primary key, title varchar(120), instructor_id int, level varchar(20), duration_weeks int, course_fee int, mode varchar(20)", cs)
            + table("batch", "batch_id int primary key, course_id int, start_date varchar(12), timing varchar(20), seats_available int", ba)
            + table("policy", "policy_id int primary key, policy_name varchar(60), policy_text text", fq))


def grocer(r):
    it = [("Basmati Rice", "Staples", "India Gate", "5 kg", 640, True), ("Toor Dal", "Staples", "Tata Sampann", "1 kg", 185, True),
          ("Whole Wheat Atta", "Staples", "Aashirvaad", "10 kg", 465, True), ("Full Cream Milk", "Dairy", "Amul", "1 l", 68, True),
          ("Paneer", "Dairy", "Amul", "200 g", 95, True), ("Greek Yogurt", "Dairy", "Epigamia", "400 g", 160, True),
          ("Brown Eggs", "Eggs", "Eggoz", "12 pcs", 145, False), ("Chicken Breast", "Meat", "Licious", "500 g", 310, False),
          ("Mango Juice", "Beverages", "Real", "1 l", 120, True), ("Green Tea", "Beverages", "Tetley", "100 bags", 420, True),
          ("Dark Chocolate", "Snacks", "Amul", "150 g", 175, True), ("Potato Chips", "Snacks", "Lays", "90 g", 40, True)]
    items = [(i, *x[:4], x[4], r.choice([0, 0, 5, 10, 15]), r.choice([0, 7, 14, 30, 55]), x[5]) for i, x in enumerate(it, 1)]
    areas = [(1, "Kothrud", "411038", 30, 25), (2, "Aundh", "411007", 45, 35), (3, "Hadapsar", "411028", 60, 49), (4, "Wakad", "411057", 50, 40)]
    od = [(9000 + i, r.randint(1, 4), dt.datetime(2026, 12, 20, 9) + dt.timedelta(minutes=37 * i), r.choice(["Packed", "Out for delivery", "Delivered"]), r.randrange(150, 2400)) for i in range(1, 31)]
    kv = [("Return of fresh items", "Fresh items can be returned to the delivery person at the door only."), ("Minimum order", "The minimum order value is 149."),
          ("Payment methods", "We accept UPI, cards and cash on delivery.")]
    return (table("grocery_items", "item_id int primary key, item_name text, aisle text, brand text, pack_size text, selling_price int, discount_percent int, units_in_stock int, is_vegetarian boolean", items)
            + table("delivery_areas", "area_id int primary key, area_name text, pincode text, delivery_time_mins int, delivery_charge int", areas)
            + table("customer_orders", "order_no int primary key, area_id int references delivery_areas(area_id), placed_at timestamp, order_status text, bill_amount int", od)
            + table("store_info", "info_title text, info_text text", kv))


def tours(r):  # held out: composite style names, no declared keys, durations and guides
    dest = [("DST1", "Spiti Valley", "Himachal Pradesh"), ("DST2", "Hampi", "Karnataka"), ("DST3", "Havelock Island", "Andaman"), ("DST4", "Munnar", "Kerala"), ("DST5", "Rann of Kutch", "Gujarat")]
    gd = [(1, "Lobsang Negi", "Hindi, English", 11), (2, "Harish Gowda", "Kannada, English", 6), (3, "Ruth Fernandes", "English, Hindi", 9)]
    pk = [("PKG-101", "Spiti Winter Expedition", "DST1", 8, 34500, "Hard", 1, True), ("PKG-102", "Spiti Road Trip", "DST1", 6, 26800, "Moderate", 1, True),
          ("PKG-103", "Hampi Heritage Walk", "DST2", 3, 9800, "Easy", 2, False), ("PKG-104", "Havelock Scuba Week", "DST3", 7, 41200, "Moderate", 3, True),
          ("PKG-105", "Munnar Tea Trails", "DST4", 4, 13900, "Easy", 3, True), ("PKG-106", "Rann Utsav Special", "DST5", 3, 15600, "Easy", 2, False)]
    dep = []
    for p in pk:
        for _ in range(3):
            dep.append((len(dep) + 1, p[0], dt.date(2027, 1, 2) + dt.timedelta(days=r.randrange(90)), r.randint(0, 14)))
    bk = [(f"TR{300+i}", r.choice(dep)[0], r.randint(1, 5), r.choice(["Confirmed", "Waitlisted", "Cancelled"]), r.randrange(8000, 90000, 100)) for i in range(1, 26)]
    tm = [("Cancellation charges", "Cancel 15 days before departure for a 90 percent refund. No refund within 7 days of departure."),
          ("Travel insurance", "Travel insurance is not included. It can be added for 600 per traveller."), ("Group discount", "Groups of 8 or more get 5 percent off.")]
    return (table("destinations", "dest_code text, place text, state text", dest)
            + table("guides", "guide_id int, guide_name text, languages text, years_experience int", gd)
            + table("tour_packages", "package_code text, package_title text, dest_code text, days int, cost_per_person int, difficulty text, guide_id int, meals_included boolean", pk)
            + table("departures", "departure_id int, package_code text, departs_on date, seats_remaining int", dep)
            + table("trip_bookings", "booking_ref text, departure_id int, travellers int, booking_state text, amount_paid int", bk)
            + table("terms", "clause text, clause_text text", tm))


def petshop(r):
    br = [(1, "Labrador", "Dog", "Large"), (2, "Beagle", "Dog", "Medium"), (3, "Persian", "Cat", "Medium"), (4, "Cockatiel", "Bird", "Small")]
    goods = [(1, "Puppy Kibble", "Food", "Dog", 1250.0, 40), (2, "Salmon Cat Treats", "Food", "Cat", 340.0, 0), (3, "Rope Chew Toy", "Toys", "Dog", 299.0, 25),
             (4, "Feather Wand", "Toys", "Cat", 180.0, 14), (5, "Orthopedic Pet Bed", "Bedding", "Dog", 2899.0, 6), (6, "Bird Cage Deluxe", "Housing", "Bird", 4550.0, 3),
             (7, "Clumping Litter", "Hygiene", "Cat", 799.0, 31), (8, "Neem Shampoo", "Hygiene", "Dog", 425.0, 0)]
    sv = [(1, "Full Grooming", 1499, 90), (2, "Nail Trim", 249, 15), (3, "Bath and Dry", 699, 45), (4, "Vet Consultation", 600, 20)]
    gr = [(1, "Asmita Kale", 4.8), (2, "Bharat Solanki", 4.4), (3, "Celine Pinto", 4.9)]
    ap = [(200 + i, r.randint(1, 4), r.randint(1, 3), dt.date(2026, 12, 20) + dt.timedelta(days=r.randrange(25)), r.choice(["Scheduled", "Done", "Cancelled"])) for i in range(1, 31)]
    hr = [("Monday", "Closed", None), ("Tuesday", "10:00", "19:00"), ("Wednesday", "10:00", "19:00"), ("Thursday", "10:00", "19:00"), ("Friday", "10:00", "20:00"), ("Saturday", "09:00", "20:00"), ("Sunday", "09:00", "17:00")]
    qa = [("Can I return opened pet food?", "Opened food cannot be returned. Sealed packs can be exchanged within 14 days."),
          ("Do pets need vaccination for grooming?", "Yes. Please carry a vaccination record that is less than one year old.")]
    return (table("breeds", "breed_id serial primary key, breed text, species text, size text", br)
            + table("merchandise", "sku int primary key, title text, section text, pet_type text, retail_price numeric(8,2), units_available int", goods)
            + table("services", "service_id int primary key, service text, price_rs int, minutes int", sv)
            + table("groomers", "groomer_id int primary key, groomer text, avg_rating numeric(2,1)", gr)
            + table("service_visits", "visit_no int primary key, service_id int references services, groomer_id int references groomers, visit_date date, visit_status text", ap)
            + table("opening_hours", "day text, opens_at text, closes_at text", hr)
            + table("questions", "q text, a text", qa))


def electronics(r):  # held out: prices on the variant, warranty in its own table, stock per outlet
    dev = [("P1", "Nimbus X2", "Nimbus", "Smartphone", 6.5), ("P2", "Nimbus Lite", "Nimbus", "Smartphone", 6.1), ("P3", "Zenbook Air 14", "Asura", "Laptop", 14.0),
           ("P4", "TitanBook Pro", "Titan", "Laptop", 16.0), ("P5", "EchoBuds 3", "Sonique", "Earbuds", None), ("P6", "Sonique Bass 700", "Sonique", "Headphones", None),
           ("P7", "ClearView 55", "Lumio", "Television", 55.0), ("P8", "ClearView 43", "Lumio", "Television", 43.0)]
    opts = {"P1": [("128 GB", 24999), ("256 GB", 28999)], "P2": [("64 GB", 13499), ("128 GB", 15499)], "P3": [("512 GB", 72990)], "P4": [("512 GB", 118900), ("1 TB", 134900)],
            "P5": [("Standard", 4999)], "P6": [("Standard", 8490)], "P7": [("Standard", 46990)], "P8": [("Standard", 29990)]}
    colours = {"P1": ["Black", "Blue"], "P2": ["Black", "Green"], "P3": ["Silver"], "P4": ["Grey"], "P5": ["White", "Black"], "P6": ["Black"], "P7": ["Black"], "P8": ["Black"]}
    var, stk = [], []
    for d in dev:
        for size, price in opts[d[0]]:
            for col in colours[d[0]]:
                var.append((len(var) + 1, d[0], col, size, price))
                for o in (1, 2, 3):
                    stk.append((o, var[-1][0], r.choice([0, 0, 2, 5, 9])))
    outlets = [(1, "MG Road", "Bengaluru", "08040001000", "10 AM - 9 PM"), (2, "Banjara Hills", "Hyderabad", "04040002000", "11 AM - 9 PM"), (3, "Anna Nagar", "Chennai", "04440003000", "10 AM - 8 PM")]
    warr = [("Smartphone", 12), ("Laptop", 24), ("Earbuds", 6), ("Headphones", 12), ("Television", 36)]
    so = [(f"SO-{4000+i}", r.choice(var)[0], dt.date(2026, 12, 1) + dt.timedelta(days=i), r.choice(["Packed", "In Transit", "Delivered", "Returned"]), dt.date(2026, 12, 5) + dt.timedelta(days=i)) for i in range(1, 21)]
    sp = [("Exchange offer", "Old phones are accepted for exchange at any outlet. The value is decided after inspection."), ("Return window", "Unopened devices can be returned within 7 days with the bill."),
          ("Home installation", "Television installation at home is free within the city.")]
    return (table("devices", "device_code text, device_name text, brand text, device_type text, screen_inches numeric(4,1)", dev)
            + table("device_options", "option_id int, device_code text, colour text, storage text, price_inr int", var)
            + table("outlets", "outlet_id int, outlet_name text, city text, contact_phone text, hours text", outlets)
            + table("outlet_stock", "outlet_id int, option_id int, units int", stk)
            + table("warranty_terms", "device_type text, months int", warr)
            + table("sales_orders", "order_ref text, option_id int, ordered_on date, order_state text, delivery_due date", so)
            + table("support_articles", "title text, article text", sp))


def salon(r):  # held out: services and stylists linked through a many-to-many table
    sv = [(1, "Haircut", "Hair", 450, 40), (2, "Hair Spa", "Hair", 1200, 60), (3, "Global Hair Colour", "Hair", 3500, 120), (4, "Classic Facial", "Skin", 900, 50),
          (5, "Gold Facial", "Skin", 2200, 75), (6, "Manicure", "Nails", 500, 35), (7, "Pedicure", "Nails", 650, 45), (8, "Bridal Makeup", "Makeup", 15000, 180)]
    st = [(1, "Farah Contractor", 8, True), (2, "Vivek Rane", 5, False), (3, "Mitali Bora", 12, True), (4, "Jenny Lepcha", 3, False)]
    can = [(1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (3, 4), (3, 5), (3, 8), (4, 6), (4, 7), (4, 4)]
    br = [(1, "Viman Nagar", "Pune", "10:00", "20:00"), (2, "Bandra", "Mumbai", "09:30", "21:30")]
    wk = [(s, r.choice([1, 2])) for s in range(1, 5)]
    pk = [(1, "Festive Glow", "Gold Facial, Manicure, Pedicure", 2999, dt.date(2027, 1, 31)), (2, "Hair Revival", "Haircut, Hair Spa", 1499, dt.date(2027, 2, 28))]
    ap = [(800 + i, r.randint(1, 8), r.randint(1, 4), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(14)), r.choice(["Confirmed", "Cancelled", "Waiting"])) for i in range(1, 21)]
    ru = [("Late arrival", "If you are more than 15 minutes late the appointment may be moved."), ("Advance payment", "Bridal bookings need 30 percent advance. Other services need no advance."),
          ("Patch test", "A patch test is done 24 hours before any colour service.")]
    return (table("treatments", "treatment_id int primary key, treatment text, category text, price int, duration_minutes int", sv)
            + table("stylists", "stylist_id int primary key, stylist_name text, experience_years int, home_service boolean", st)
            + table("stylist_treatments", "stylist_id int references stylists, treatment_id int references treatments", can)
            + table("salons", "salon_id int primary key, area text, city text, opens time, closes time", br)
            + table("stylist_salon", "stylist_id int references stylists, salon_id int references salons", wk)
            + table("combo_offers", "offer_id int primary key, offer_name text, includes text, offer_price int, valid_till date", pk)
            + table("appointments", "appointment_no int primary key, treatment_id int references treatments, stylist_id int references stylists, on_date date, status text", ap)
            + table("salon_rules", "rule_name text, rule_text text", ru))


def library(r):  # third pair: copies per branch, loans, membership tiers
    au = [(1, "Kavita Rau"), (2, "Daniel Okoro"), (3, "Sudha Venkat"), (4, "Mark Ellison")]
    bk = [(1, "The Monsoon Ledger", 1, "Fiction", "English", 2019, 312), (2, "Salt and Cedar", 2, "Fiction", "English", 2021, 268), (3, "Everyday Statistics", 4, "Science", "English", 2016, 410),
          (4, "Tamil Kitchen Stories", 3, "Cooking", "Tamil", 2018, 196), (5, "Stars Over Ladakh", 1, "Travel", "English", 2022, 240), (6, "Learn Chess Fast", 4, "Children", "English", 2014, 96),
          (7, "Neeli Nadi", 3, "Fiction", "Hindi", 2020, 224), (8, "Gardens of Mysore", 3, "Travel", "Kannada", 2011, 150)]
    br = [(1, "Central Library", "Station Road", "09:00", "20:00", 60), (2, "Lakeside Reading Room", "Lake View Road", "10:00", "18:00", 25)]
    cp = [(b, k[0], r.choice([0, 1, 2, 3])) for k in bk for b in (1, 2)]
    ti = [(1, "Student", 300, 2, 14), (2, "Regular", 600, 4, 21), (3, "Family", 1100, 10, 21)]
    ln = [(6000 + i, r.randint(1, 8), dt.date(2026, 12, 1) + dt.timedelta(days=r.randrange(24)), dt.date(2026, 12, 28) + dt.timedelta(days=r.randrange(14)), r.choice(["On loan", "Returned", "Overdue"])) for i in range(1, 26)]
    ev = [(1, "Story Hour", dt.date(2027, 1, 9), "11:00", 1, 30), (2, "Poetry Evening", dt.date(2027, 1, 16), "18:00", 2, 40), (3, "Chess Meet", dt.date(2027, 1, 23), "16:00", 1, 24)]
    ho = [("Late fee", "Late returns are charged 5 per day for each book."), ("Lost books", "If you lose a book you pay its cover price plus 50."), ("Wi-Fi", "Free Wi-Fi is available to all members. Ask the desk for the password.")]
    return (table("author", "author_id int primary key, author_name text", au) + table("book", "book_id int primary key, title text, author_id int references author, genre text, language text, published_year int, pages int", bk)
            + table("branch", "branch_id int primary key, branch_name text, address text, open_time time, close_time time, seating int", br) + table("branch_copies", "branch_id int references branch, book_id int references book, copies_available int", cp)
            + table("membership_tier", "tier_id int primary key, tier text, annual_fee int, max_books int, loan_days int", ti) + table("loan", "loan_id int primary key, book_id int references book, issued_on date, due_date date, loan_status text", ln)
            + table("event", "event_id int primary key, event_name text, event_date date, starts_at time, branch_id int references branch, spots int", ev) + table("house_info", "topic text, information text", ho))


def carrental(r):  # third pair: camel case, text prices, no keys
    cl = [(1, "Hatchback", "Rs 1,400", "Rs 3,000"), (2, "Sedan", "Rs 2,100", "Rs 5,000"), (3, "SUV", "Rs 3,600", "Rs 8,000"), (4, "Luxury", "Rs 9,800", "Rs 25,000")]
    ca = [("KA01", "Maruti Swift", 1, "Petrol", "Manual", 5), ("KA02", "Tata Altroz", 1, "Diesel", "Manual", 5), ("KA03", "Honda City", 2, "Petrol", "Automatic", 5), ("KA04", "Hyundai Verna", 2, "Petrol", "Manual", 5),
          ("KA05", "Mahindra XUV700", 3, "Diesel", "Automatic", 7), ("KA06", "Toyota Innova", 3, "Diesel", "Manual", 7), ("KA07", "Mercedes C Class", 4, "Petrol", "Automatic", 5), ("KA08", "Tata Nexon EV", 3, "Electric", "Automatic", 5)]
    lo = [(1, "Airport Counter", "Bengaluru", "24 hours"), (2, "Jayanagar Hub", "Bengaluru", "8 AM - 9 PM"), (3, "Mysuru Desk", "Mysuru", "9 AM - 7 PM")]
    pl = [(c[0], r.choice([1, 2, 3]), r.choice(["Available", "Available", "Rented"])) for c in ca]
    ex = [(1, "Child Seat", 150), (2, "GPS Unit", 100), (3, "Extra Driver", 400), (4, "Roof Carrier", 250)]
    re_ = [(f"RN{900+i}", r.choice(ca)[0], dt.date(2026, 12, 20) + dt.timedelta(days=r.randrange(15)), r.randint(1, 6), r.choice(["Upcoming", "Active", "Closed", "Cancelled"])) for i in range(1, 21)]
    fq = [("What documents do I need?", "Carry your driving licence and one photo ID. International visitors also need a passport."), ("What is the fuel policy?", "Return the car with the same fuel level. Missing fuel is charged at pump price."),
          ("What is the minimum age to rent?", "The driver must be at least 21 years old. Luxury cars need a driver of 25 or older."), ("Is there a kilometre limit?", "Each day includes 250 km. Extra distance is charged at 12 per km.")]
    return (table('"CarClass"', '"ClassID" int, "ClassName" text, "DailyRate" text, "SecurityDeposit" text', cl) + table('"Cars"', '"CarCode" text, "CarName" text, "ClassID" int, "FuelType" text, "Transmission" text, "SeatCount" int', ca)
            + table('"PickupPoints"', '"PointID" int, "PointName" text, "City" text, "WorkingHours" text', lo) + table('"CarLocation"', '"CarCode" text, "PointID" int, "CurrentStatus" text', pl)
            + table('"AddOns"', '"AddOnID" int, "AddOnName" text, "PricePerDay" int', ex) + table('"Rentals"', '"RentalNo" text, "CarCode" text, "PickupDate" date, "RentalDays" int, "RentalStatus" text', re_)
            + table('"Faq"', '"Question" text, "Answer" text', fq))


def vetcare(r):  # fourth pair: pet owners' contact details beside public data, no declared keys on visits
    ow = [(i, n, f"98{r.randrange(10**8):08d}", f"{r.randint(1, 90)} {r.choice(['Lake Road', 'MG Road', 'Temple Street'])}") for i, n in enumerate(["Rohit Shah", "Meena Pillai", "Aditya Rane", "Sunita Ghosh", "Imtiaz Ali", "Karuna Dutt"], 1)]
    pe = [(1, "Bruno", "Dog", "Boxer", 1), (2, "Misty", "Cat", "Persian", 2), (3, "Coco", "Dog", "Pug", 3), (4, "Kiwi", "Bird", "Budgie", 4), (5, "Simba", "Cat", "Indie", 5), (6, "Rocky", "Dog", "Labrador", 6)]
    ve = [(1, "Dr Leena Kurup", "Surgery", 11, 900), (2, "Dr Harsh Vora", "Dermatology", 6, 700), (3, "Dr Paul Dsouza", "General", 15, 600), (4, "Dr Ritu Anand", "Dentistry", 8, 800)]
    ro = [(1, 1, "Mon"), (2, 1, "Thu"), (3, 2, "Tue"), (4, 2, "Sat"), (5, 3, "Mon"), (6, 3, "Wed"), (7, 3, "Fri"), (8, 4, "Sat")]
    pr = [(1, "Rabies Vaccine", "Vaccination", 450, 15), (2, "Tick Treatment", "Skin", 850, 30), (3, "Teeth Cleaning", "Dental", 1800, 60), (4, "Spay Surgery", "Surgery", 6500, 120), (5, "Puppy Combo Vaccine", "Vaccination", 950, 15), (6, "X-Ray", "Diagnostics", 1200, 20)]
    me = [(1, "Tick Guard Spray", 380, 14, False), (2, "Joint Care Tablets", 620, 0, True), (3, "Ear Drops", 210, 22, True), (4, "Deworming Syrup", 160, 9, False)]
    vi = [(3100 + i, r.randint(1, 6), r.randint(1, 4), r.randint(1, 6), dt.date(2026, 12, 20) + dt.timedelta(days=r.randrange(20)), r.choice(["Confirmed", "Completed", "Cancelled"])) for i in range(1, 19)]
    no = [("Emergency care", "The hospital treats emergencies at any hour. An emergency fee of 1500 applies between 10 pm and 7 am."), ("Cancellation", "Visits can be cancelled free of charge up to 4 hours before the slot."),
          ("Boarding", "Dogs and cats can stay overnight for 700 per night. Vaccination papers are needed."), ("Payment", "We accept cash, cards and UPI. Pet insurance claims are settled by the insurer.")]
    return (table("owners", "owner_id int, owner_name text, phone text, street text", ow) + table("pets", "pet_id int, pet_name text, species text, breed text, owner_id int", pe)
            + table("vets", "vet_id int, vet_name text, field text, years_experience int, consult_fee int", ve) + table("vet_roster", "roster_id int, vet_id int, weekday text", ro)
            + table("procedures", "proc_id int, proc_name text, category text, price_inr int, duration_min int", pr)
            + table("medicines", "med_id int, med_name text, price_inr int, units_left int, prescription_required boolean", me)
            + table("visits", "visit_id int, pet_id int, vet_id int, proc_id int, visit_date date, visit_status text", vi) + table("care_notes", "topic text, note text", no))


def diner(r):  # fourth pair: restaurant chain, dietary labels, delivery zones per outlet, prices as text
    ou = [(1, "Koregaon Kitchen", "Pune", "11:30", "23:00", 70, True), (2, "Bandra Bistro", "Mumbai", "12:00", "23:30", 55, False), (3, "Hinjewadi Express", "Pune", "10:00", "22:00", 30, True)]
    se = [(1, "Starters"), (2, "Mains"), (3, "Desserts"), (4, "Drinks")]
    di = [(1, "Paneer Tikka", 1, "Veg", "Medium", "Rs. 280"), (2, "Chicken Wings", 1, "Non-Veg", "Hot", "Rs. 340"), (3, "Hara Bhara Kebab", 1, "Veg", "Mild", "Rs. 240"), (4, "Butter Chicken", 2, "Non-Veg", "Medium", "Rs. 460"),
          (5, "Dal Makhani", 2, "Veg", "Mild", "Rs. 320"), (6, "Goan Fish Curry", 2, "Non-Veg", "Hot", "Rs. 520"), (7, "Mushroom Biryani", 2, "Vegan", "Medium", "Rs. 360"), (8, "Gulab Jamun", 3, "Veg", "None", "Rs. 120"),
          (9, "Chocolate Brownie", 3, "Veg", "None", "Rs. 210"), (10, "Mango Lassi", 4, "Veg", "None", "Rs. 140"), (11, "Cold Coffee", 4, "Veg", "None", "Rs. 160")]
    al = [(2, "Dairy"), (4, "Dairy"), (4, "Nuts"), (6, "Fish"), (9, "Gluten"), (9, "Nuts"), (10, "Dairy")]
    zo = [(1, "Kalyani Nagar", 30, 35), (1, "Viman Nagar", 45, 45), (2, "Khar", 40, 30), (3, "Wakad", 35, 40)]
    rs = [(f"TB{200+i}", r.randint(1, 3), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(9)), r.randint(2, 8), r.choice(["Rohit Shah", "Nora Fernandes", "Vivek Menon"]), f"97{r.randrange(10**8):08d}", r.choice(["Confirmed", "Waitlisted", "Cancelled"])) for i in range(1, 15)]
    de = [(1, "Weekday Lunch Deal", "Any main with a drink", "Rs. 399", dt.date(2027, 1, 31)), (2, "Family Feast", "Two starters, three mains and two desserts", "Rs. 1,899", dt.date(2027, 2, 15))]
    fa = [("Do you take birthday party bookings?", "Yes, groups of 15 or more can book a private area two days ahead."), ("Is outside cake allowed?", "Outside cakes are allowed. There is no cutting charge."), ("Do you have high chairs for kids?", "High chairs are available at every outlet."),
          ("Which payment methods are accepted?", "Cash, cards and UPI are accepted at all outlets.")]
    return (table("outlets", "outlet_id int primary key, outlet_name text, city text, opens_at time, closes_at time, seats int, has_parking boolean", ou) + table("menu_sections", "section_id int primary key, section_name text", se)
            + table("dishes", "dish_id int primary key, dish_name text, section_id int references menu_sections, diet text, spice_level text, price text", di) + table("dish_allergens", "dish_id int references dishes, allergen text", al)
            + table("delivery_zones", "outlet_id int references outlets, zone text, delivery_fee int, delivery_minutes int", zo)
            + table("table_reservations", "booking_ref text, outlet_id int references outlets, booked_for date, party_size int, guest_name text, guest_phone text, state text", rs)
            + table("deals", "deal_id int primary key, deal_name text, includes text, deal_price text, valid_until date", de) + table("faq", "question text, answer text", fa))


def realty(r):  # fifth pair: rentals, people under an unusual table name, prices in rupees per month
    lo = [(1, "Harsh Goenka", "9811002200", "harsh@example.com"), (2, "Pooja Sinha", "9811002201", "pooja@example.com"), (3, "Yusuf Merchant", "9811002202", "yusuf@example.com")]
    ag = [(1, "Nidhi Kapoor", "Hindi, English", "9900110011"), (2, "Samuel Raj", "Tamil, English", "9900110012")]
    li = [("P-101", "Sunrise Heights 1BHK", "Baner", "Apartment", 1, 620, 18500, 50000, True, True, dt.date(2027, 1, 5), 1, 1), ("P-102", "Lakeview Villa", "Aundh", "Villa", 4, 2800, 95000, 300000, True, True, dt.date(2027, 2, 1), 2, 1),
          ("P-103", "Metro Studio", "Hadapsar", "Studio", 1, 380, 12000, 30000, False, False, dt.date(2026, 12, 28), 1, 2), ("P-104", "Green Park 2BHK", "Baner", "Apartment", 2, 980, 27500, 80000, True, False, dt.date(2027, 1, 15), 3, 2),
          ("P-105", "Orchid Residency 3BHK", "Kothrud", "Apartment", 3, 1450, 41000, 120000, False, True, dt.date(2027, 1, 10), 2, 2), ("P-106", "Hillside Bungalow", "Kothrud", "Villa", 3, 2100, 68000, 200000, True, False, dt.date(2027, 3, 1), 3, 1)]
    am = [("P-101", "Gym"), ("P-101", "Lift"), ("P-102", "Swimming Pool"), ("P-102", "Garden"), ("P-104", "Lift"), ("P-104", "Power Backup"), ("P-105", "Gym"), ("P-105", "Clubhouse"), ("P-106", "Garden")]
    vi = [(700 + i, r.choice(li)[0], dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(12)), r.choice(["Anil Kohli", "Farida Shaikh"]), f"98{r.randrange(10**8):08d}", r.choice(["Scheduled", "Done", "Cancelled"])) for i in range(1, 13)]
    te = [("Brokerage", "Brokerage is 15 days of rent, paid once at move-in."), ("Notice period", "Either side must give 30 days written notice."), ("Police verification", "We arrange tenant verification. It takes 3 to 5 days."), ("Lock-in", "Most homes have a 6 month lock-in. Leaving earlier costs one month of rent.")]
    return (table("landlords", "landlord_id int, full_name text, contact_no text, mail_id text", lo) + table("agents", "agent_id int, agent_name text, speaks text, mobile text", ag)
            + table("listings", "listing_code text, title text, locality text, property_type text, bedrooms int, area_sqft int, monthly_rent int, deposit int, furnished boolean, pet_friendly boolean, available_from date, landlord_id int, agent_id int", li)
            + table("listing_amenities", "listing_code text, amenity text", am) + table("site_visits", "visit_no int, listing_code text, visit_on date, visitor text, visitor_mobile text, state text", vi)
            + table("terms", "clause text, explanation text", te))


def busline(r):  # fifth pair: routes with two places each, seat classes, fares in a child table, abbreviated names
    ro = [(1, "Pune", "Goa", 450, 10), (2, "Pune", "Mumbai", 150, 4), (3, "Mumbai", "Surat", 280, 6), (4, "Bengaluru", "Chennai", 350, 7), (5, "Bengaluru", "Mysuru", 145, 3)]
    bu = [(1, "Night Rider", "AC Sleeper", 30, True), (2, "City Hopper", "Non AC Seater", 45, False), (3, "Royal Cruiser", "AC Seater", 40, True)]
    tr = [(1, 1, 1, "21:30", "07:30", 12), (2, 2, 3, "07:00", "11:00", 0), (3, 2, 2, "15:00", "19:15", 21), (4, 3, 1, "22:00", "04:00", 5), (5, 4, 3, "08:30", "15:30", 17), (6, 5, 2, "10:00", "13:00", 30)]
    fa = [(1, 1100), (2, 480), (3, 290), (4, 750), (5, 820), (6, 210)]
    bk = [(f"PNR{4400+i}", r.randint(1, 6), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(10)), r.randint(1, 4), r.choice(["Confirmed", "Waitlisted", "Cancelled"]), f"99{r.randrange(10**8):08d}") for i in range(1, 16)]
    ru = [("Luggage", "Each passenger may carry 15 kg free. Extra bags cost 10 per kg."), ("Cancellation", "Cancel 12 hours before departure for an 80 percent refund. Later cancellations are not refunded."), ("Pets", "Pets are not allowed on any bus."), ("Child fare", "Children under 5 travel free without a seat.")]
    return (table("routes", "route_id int primary key, origin text, destination text, distance_km int, travel_hours int", ro) + table("buses", "bus_id int primary key, bus_name text, bus_type text, total_seats int, charging_point boolean", bu)
            + table("trips", "trip_id int primary key, route_id int references routes, bus_id int references buses, dep_time time, arr_time time, seats_left int", tr) + table("fares", "trip_id int references trips, fare_inr int", fa)
            + table("bookings", "pnr text primary key, trip_id int references trips, travel_date date, seats_booked int, booking_status text, passenger_mobile text", bk) + table("travel_rules", "topic text, rule text", ru))


def cinema(r):  # sixth pair: shows link films and halls, ticket classes in their own table, dates native
    fi = [(1, "Monsoon Express", "Hindi", "Drama", 138, "UA", 4.3), (2, "Iron Harbour", "English", "Action", 122, "A", 3.9), (3, "Chhota Jasoos", "Hindi", "Comedy", 105, "U", 4.6), (4, "Kadal Paatu", "Tamil", "Romance", 146, "U", 4.1)]
    ha = [(1, "Screen 1", 180, True), (2, "Screen 2", 120, False), (3, "Gold Lounge", 40, True)]
    d = dt.date(2026, 12, 26)
    sh = [(1, 1, 1, d, "10:00", 64), (2, 1, 3, d, "19:30", 6), (3, 2, 1, d, "22:15", 88), (4, 3, 2, d, "13:00", 0), (5, 3, 2, d + dt.timedelta(1), "11:15", 73), (6, 4, 1, d + dt.timedelta(1), "16:40", 102)]
    ti = [(1, "Regular", 220), (2, "Premium", 340), (3, "Recliner", 650)]
    sn = [(1, "Salted Popcorn", "Large", 260), (2, "Caramel Popcorn", "Large", 310), (3, "Nachos", "Regular", 190), (4, "Cola", "Regular", 120), (5, "Veg Burger", "Regular", 180)]
    bk = [(f"BMX{70+i}", r.randint(1, 6), r.choice(["Rohit Shah", "Leela Bose", "Imran Gill"]), f"96{r.randrange(10**8):08d}", r.randint(1, 5), r.choice(["Paid", "Refunded", "Pending"])) for i in range(1, 15)]
    ru = [("Refunds", "Tickets can be refunded up to 2 hours before the show. A fee of 30 per ticket is kept."), ("Outside food", "Outside food and drinks are not allowed inside the cinema."), ("Age limit", "Films rated A are only for viewers aged 18 or older. Carry a photo ID."), ("Parking", "Parking costs 50 for cars and 20 for two wheelers for the first 3 hours.")]
    return (table("films", "film_id int primary key, film_title text, language text, genre text, runtime_min int, certificate text, viewer_rating numeric(2,1)", fi) + table("halls", "hall_id int primary key, hall_name text, seats int, dolby_sound boolean", ha)
            + table("shows", "show_id int primary key, film_id int references films, hall_id int references halls, show_date date, start_time time, seats_left int", sh)
            + table("ticket_classes", "class_id int primary key, class_name text, price int", ti) + table("snacks", "snack_id int primary key, snack_name text, size text, price int", sn)
            + table("bookings", "booking_code text primary key, show_id int references shows, booked_by text, mobile text, seats int, payment_status text", bk) + table("house_rules", "topic text, rule text", ru))


def laundry(r):  # sixth pair: a price matrix of garment by service, camel case, no keys, prices as text
    ga = [(1, "Shirt", "Daily Wear"), (2, "Saree", "Ethnic"), (3, "Suit 2 Piece", "Formal"), (4, "Blanket Double", "Home"), (5, "Curtain Panel", "Home"), (6, "Lehenga", "Ethnic")]
    se = [(1, "Wash and Iron", 48), (2, "Dry Cleaning", 72), (3, "Steam Press", 24)]
    base = {1: (35, 90, 15), 2: (120, 260, 70), 3: (None, 420, 110), 4: (240, 480, None), 5: (90, 210, 40), 6: (None, 850, 200)}
    pr = [(g, s, f"INR {base[g][s - 1]}") for g in base for s in (1, 2, 3) if base[g][s - 1]]
    br = [(1, "Kothrud Counter", "Pune", "09:00", "20:00", "Tuesday", "020-4455661"), (2, "Andheri Counter", "Mumbai", "08:30", "21:00", "Monday", "022-4455662")]
    ar = [(1, "Karve Nagar", 40), (1, "Warje", 60), (2, "Versova", 50)]
    od = [(8800 + i, r.randint(1, 2), dt.date(2026, 12, 15) + dt.timedelta(days=r.randrange(9)), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(5)), r.choice(["Received", "In Process", "Ready", "Delivered"]), r.choice([240, 380, 520, 910]), r.choice(["Rohit Shah", "Asha Pillai"])) for i in range(1, 17)]
    fq = [("Do you pick up from home?", "Yes, pickup is free on orders above 500."), ("What if a garment is damaged?", "We pay up to 5 times the cleaning charge of that garment."), ("How long do you keep unclaimed clothes?", "Clothes are kept for 60 days."), ("Do you have express service?", "Express service is ready in 12 hours and costs double.")]
    return (table('"Garments"', '"GarmentID" int, "GarmentName" text, "GarmentGroup" text', ga) + table('"Services"', '"ServiceID" int, "ServiceName" text, "TurnaroundHours" int', se) + table('"RateCard"', '"GarmentID" int, "ServiceID" int, "Rate" text', pr)
            + table('"Counters"', '"CounterID" int, "CounterName" text, "City" text, "OpensAt" time, "ClosesAt" time, "WeeklyOff" text, "Phone" text', br) + table('"DeliveryAreas"', '"CounterID" int, "Area" text, "DeliveryCharge" int', ar)
            + table('"LaundryOrders"', '"OrderNo" int, "CounterID" int, "ReceivedOn" date, "DueOn" date, "Status" text, "Amount" int, "CustomerName" text', od) + table('"FAQ"', '"Question" text, "Answer" text', fq))


def nursery(r):  # seventh pair: plants with care traits, pots, stock per garden centre, half the keys undeclared
    pl = [(1, "Areca Palm", "Indoor", "Low", "Twice a week", 450, True), (2, "Money Plant", "Indoor", "Low", "Once a week", 150, False), (3, "Hibiscus", "Flowering", "High", "Daily", 220, True), (4, "Snake Plant", "Indoor", "Low", "Every two weeks", 380, False),
          (5, "Tulsi", "Herb", "High", "Daily", 60, True), (6, "Bougainvillea", "Flowering", "High", "Twice a week", 310, True), (7, "Mint", "Herb", "Medium", "Daily", 50, True), (8, "Jade Plant", "Succulent", "Medium", "Once a week", 180, False)]
    po = [(1, "Terracotta Pot", 8, "Clay", 120), (2, "Terracotta Pot", 12, "Clay", 210), (3, "Hanging Basket", 10, "Plastic", 160), (4, "Ceramic Planter", 6, "Ceramic", 340)]
    gc = [(1, "Hebbal Garden", "Bengaluru", "8:00 AM", "7:00 PM", "08041223344"), (2, "ECR Garden", "Chennai", "7:30 AM", "6:30 PM", "04423456677")]
    st = [(p[0], g, r.choice([0, 3, 7, 12, 25])) for p in pl for g in (1, 2)]
    gd = [(1, "Balcony Setup", "Design visit, 10 plants and soil", 6500, 2), (2, "Monthly Maintenance", "Pruning, feeding and pest check", 1200, 1), (3, "Terrace Garden", "Design, drainage, 40 plants", 38000, 7)]
    sa = [(9100 + i, r.choice(["Asha Pillai", "Kiran Rao", "Nora Fernandes"]), f"95{r.randrange(10**8):08d}", r.randint(1, 8), r.randint(1, 5), dt.date(2026, 12, 10) + dt.timedelta(days=r.randrange(14)), r.choice(["Packed", "Dispatched", "Delivered"])) for i in range(1, 15)]
    ti = [("Plant guarantee", "If a plant dies within 7 days of purchase we replace it once, with a photo."), ("Repotting", "Bring your plant and we repot it for 80, soil included."), ("Bulk orders", "Orders above 50 plants get 15 percent off."), ("Shipping", "We ship within Karnataka and Tamil Nadu only. Shipping takes 2 to 4 days.")]
    return (table("plants", "plant_id int primary key, plant_name text, plant_type text, sunlight text, watering text, price int, pet_safe boolean", pl) + table("pots", "pot_id int primary key, pot_name text, diameter_inch int, material text, price int", po)
            + table("garden_centres", "centre_id int, centre_name text, city text, opens text, closes text, phone text", gc) + table("plant_stock", "plant_id int, centre_id int, qty int", st)
            + table("garden_services", "service_id int primary key, service_name text, covers text, charge int, days_needed int", gd) + table("sales_orders", "order_no int, buyer_name text, buyer_phone text, plant_id int, qty int, ordered_on date, order_status text", sa)
            + table("good_to_know", "topic text, detail text", ti))


def coworking(r):  # seventh pair: locations, desk plans, meeting rooms priced by the hour, members with companies
    lo = [(1, "Cyber Hub", "Gurugram", "3rd Floor, Tower B", 120, True), (2, "Residency Road", "Bengaluru", "18 Residency Road", 80, False), (3, "Powai Lake", "Mumbai", "Lake Boulevard", 60, True)]
    dp = [(1, "Day Pass", 599, 1, "Weekdays 9 to 7"), (2, "Flexi Desk", 6999, 30, "All days 8 to 10"), (3, "Dedicated Desk", 11999, 30, "24 hours"), (4, "Private Cabin", 42000, 30, "24 hours")]
    mr = [(1, "Neem", 1, 4, 400, False), (2, "Banyan", 1, 12, 1100, True), (3, "Cedar", 2, 6, 550, True), (4, "Teak", 3, 8, 800, True), (5, "Olive", 2, 2, 250, False)]
    de = [(1, 1, 9), (1, 2, 14), (1, 3, 0), (2, 2, 6), (2, 3, 4), (3, 1, 11), (3, 4, 1)]
    me = [(1, "Varun Seth", "varun@pixelworks.example", "Pixelworks", 3, 1), (2, "Lata Menon", "lata@brightbooks.example", "Bright Books", 2, 2), (3, "Omar Farooq", "omar@orbit.example", "Orbit Labs", 4, 3)]
    rb = [(f"MR-{500+i}", r.randint(1, 5), r.randint(1, 3), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(8)), r.choice(["10:00", "14:00", "16:30"]), r.choice(["Confirmed", "Cancelled", "Pending"])) for i in range(1, 13)]
    ev = [(1, "Founders Breakfast", 1, dt.date(2027, 1, 12), 0), (2, "Tax Filing Workshop", 2, dt.date(2027, 1, 20), 499), (3, "Design Meetup", 3, dt.date(2027, 2, 3), 0)]
    fq = [("Is there free coffee?", "Tea and coffee are free for all members and day pass holders."), ("Can I bring a guest?", "Each member can bring one guest for up to 2 hours."), ("Is there a security deposit?", "Monthly plans need a deposit of one month's fee."), ("Can I use the address for GST registration?", "Yes, with a Dedicated Desk or Private Cabin. Paperwork takes 5 working days.")]
    return (table("sites", "site_id int primary key, site_name text, city text, address text, total_seats int, has_parking boolean", lo) + table("desk_plans", "plan_id int primary key, plan_name text, fee_inr int, validity_days int, access_hours text", dp)
            + table("meeting_rooms", "room_id int primary key, room_name text, site_id int references sites, seats int, hourly_rate int, projector boolean", mr) + table("desk_availability", "site_id int references sites, plan_id int references desk_plans, open_desks int", de)
            + table("members", "member_id int primary key, full_name text, email text, company text, plan_id int references desk_plans, site_id int references sites", me)
            + table("room_bookings", "booking_id text primary key, room_id int references meeting_rooms, member_id int references members, booked_date date, slot time, booking_state text", rb)
            + table("community_events", "event_id int primary key, event_name text, site_id int references sites, event_date date, entry_fee int", ev) + table("faqs", "question text, answer text", fq))


def bakery(r):  # reproduces reported faults: prices in paise, weights in grams, flags, withdrawn cakes, 'cake' in only some cake names
    ck = [(1, "Chocolate Truffle", "Chocolate", 65000, 500, True, 24, True), (2, "Pineapple Cake", "Fruit", 48000, 500, True, 12, True), (3, "Red Velvet Cake", "Cream", 89950, 1000, False, 24, True),
          (4, "Blueberry Cheesecake", "Cheese", 120000, 1000, False, 48, True), (5, "Vanilla Tea Cake", "Tea Time", 22000, 300, True, 4, True), (6, "Mango Delight", "Fruit", 15000, 500, True, 12, False),
          (7, "Black Forest", "Chocolate", 99900, 1500, False, 24, True), (8, "Rum Ball Box", "Chocolate", 18000, 250, False, 6, True)]
    ol = [(1, "Kothrud Outlet", "Pune", "14 Paud Road", "02041110022", "08:00", "22:00", True, True), (2, "Camp Corner", "Pune", "3 East Street", "02041110033", "09:00", "21:00", False, True),
          (3, "Bandra Outlet", "Mumbai", "22 Hill Road", "02241110044", "08:30", "23:00", True, True), (4, "Thane Outlet", "Thane", "9 Gokhale Road", "02241110055", "09:00", "21:00", False, False)]
    st = [(c[0], o, r.choice([0, 2, 5, 9])) for c in ck for o in (1, 2, 3)]
    ws = [(1, "Cake Decorating Basics", 150000, 3, dt.date(2027, 1, 9)), (2, "Sourdough Weekend", 320000, 8, dt.date(2027, 1, 16))]
    od = [(6100 + i, r.randint(1, 8), r.randint(1, 3), r.choice(["Asha Pillai", "Kiran Rao"]), f"97{r.randrange(10**8):08d}", r.choice([48000, 65000, 130000]), r.choice(["Baking", "Ready", "Collected"]), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(5))) for i in range(1, 13)]
    nt = [("Custom message", "A name or short message on a cake is free."), ("Cancellation", "Cancel 24 hours before pickup for a full refund.")]
    return (table("cakes", "cake_id int primary key, cake_name text, flavour_group text, price_paise int, weight_grams int, is_eggless boolean, lead_time_hours int, active boolean", ck)
            + table("outlets", "outlet_id int primary key, outlet_name text, city text, street_address text, contact_no text, opens_at time, closes_at time, has_seating boolean, is_open boolean", ol)
            + table("cake_stock", "cake_id int references cakes, outlet_id int references outlets, pieces_left int", st) + table("workshops", "workshop_id int primary key, workshop_name text, fee_paise int, duration_hours int, held_on date", ws)
            + table("cake_orders", "order_no int primary key, cake_id int references cakes, outlet_id int references outlets, customer_name text, customer_phone text, amount_paise int, order_status text, pickup_date date", od)
            + table("house_notes", "topic text, note text", nt))


def sweetshop(r):  # the same faults in another shape: 0/1 and Y/N flags, a status word, sizes as text, phones as numbers, 'cake' as a category and inside names
    it = [(1, "Chocolate Cake", "Cakes", "500 g", 45000, 0, "Y", "active"), (2, "Chocolate Fudge Cake", "Cakes", "1 kg", 98000, 1, "Y", "active"), (3, "Chocolate Hazelnut Gateau", "Cakes", "1 kg", 39900, 0, "Y", "active"),
          (4, "Cake Rusk", "Biscuits", "250 g", 9000, 1, "Y", "active"), (5, "Kaju Katli", "Sweets", "250 g", 32000, 1, "Y", "active"), (6, "Gulab Jamun", "Sweets", "1 kg", 36000, 1, "N", "active"),
          (7, "Motichoor Laddu", "Sweets", "500 g", 21000, 1, "Y", "discontinued"), (8, "Mutton Puff", "Snacks", "100 g", 6000, 0, "Y", "active"), (9, "Paneer Puff", "Snacks", "100 g", 4500, 1, "N", "active")]
    sh = [(1, "Main Store", "Jaipur", 9829011122, 1), (2, "Station Store", "Jaipur", 9829011133, 0), (3, "Lake Store", "Udaipur", 9829011144, 1)]
    hp = [("Gift Box", "Cake", 4000), ("Candles", "Cake", 2500), ("Greeting Card", "Card", 5000)]
    od = [(f"SW-{300+i}", r.randint(1, 9), r.randint(1, 3), f"94{r.randrange(10**8):08d}", r.choice(["Placed", "Packed", "Delivered"]), r.randint(0, 1)) for i in range(1, 11)]
    return (table("menu_items", "item_id int, item_name text, section text, pack_size text, price_in_paise int, is_veg int, in_stock text, item_status text", it) + table("stores", "store_id int, store_name text, city text, contact_no bigint, has_parking int", sh)
            + table("extras", "extra_name text, goes_with text, price_in_paise int", hp) + table("shop_orders", "order_ref text, item_id int, store_id int, customer_mobile text, order_status text, is_paid int", od))


def toystore(r):  # eighth pair: age ranges, battery flag, brands in their own table, sale percentages, withdrawn toys
    br = [(1, "Brickly", "Denmark"), (2, "Zoomo", "India"), (3, "Cuddlekins", "India"), (4, "Mindspark", "Germany")]
    to = [(1, "City Fire Station", 1, "Building Sets", 6, 12, 329900, False, 10, True), (2, "Starter Brick Bucket", 1, "Building Sets", 3, 8, 149900, False, 0, True), (3, "Turbo Racer RC Car", 2, "Remote Control", 8, 14, 219900, True, 20, True),
          (4, "Sky Hopper Drone", 2, "Remote Control", 12, 99, 449900, True, 0, True), (5, "Sleepy Bear", 3, "Soft Toys", 0, 6, 79900, False, 0, True), (6, "Giggling Bunny", 3, "Soft Toys", 1, 5, 99900, True, 15, True),
          (7, "Junior Chemistry Lab", 4, "Learning", 10, 16, 189900, False, 0, True), (8, "World Map Puzzle", 4, "Puzzles", 5, 10, 59900, False, 5, True), (9, "Dino Dig Kit", 4, "Learning", 6, 12, 69900, False, 0, False)]
    sh = [(1, "Indiranagar", "Bengaluru", "112 100 Feet Road", "10:00", "21:00", "08045120011", True), (2, "Phoenix Mall", "Chennai", "Velachery Main Road", "11:00", "22:00", "04445120022", False), (3, "Jubilee Hills", "Hyderabad", "Road No. 36", "10:30", "21:30", "04045120033", True)]
    st = [(t[0], s, r.choice([0, 1, 4, 8, 15])) for t in to for s in (1, 2, 3)]
    ev = [(1, "Brick Building Day", 1, dt.date(2027, 1, 10), "11:00", 0), (2, "Chess for Beginners", 3, dt.date(2027, 1, 17), "16:00", 29900)]
    od = [(20450 + i, r.choice(["Ira Kapoor", "Joseph Mathew", "Nida Ansari"]), f"93{r.randrange(10**8):08d}", r.randint(1, 8), r.randint(1, 3), r.choice(["Confirmed", "Shipped", "Delivered", "Returned"]), dt.date(2026, 12, 12) + dt.timedelta(days=r.randrange(12)), dt.date(2026, 12, 27) + dt.timedelta(days=r.randrange(6))) for i in range(1, 15)]
    hp = [("Can I return an opened toy?", "Opened toys can be returned within 7 days only if they are faulty."), ("Do you gift wrap?", "Gift wrapping is free on orders above 999. Otherwise it costs 49."), ("Are batteries included?", "Batteries are not included with any toy. We sell AA and AAA packs at the counter."), ("Do you deliver?", "We deliver in Bengaluru, Chennai and Hyderabad within 2 days for 79.")]
    return (table("brands", "brand_id int primary key, brand_name text, country text", br) + table("toys", "toy_id int primary key, toy_name text, brand_id int references brands, toy_type text, min_age int, max_age int, price_paise int, needs_battery boolean, discount_pct int, is_active boolean", to)
            + table("shops", "shop_id int primary key, area text, city text, address text, open_time time, close_time time, contact_no text, play_zone boolean", sh) + table("shop_stock", "toy_id int references toys, shop_id int references shops, on_hand int", st)
            + table("events", "event_id int primary key, title text, shop_id int references shops, event_date date, start_time time, fee_paise int", ev)
            + table("orders", "order_id int primary key, customer_name text, customer_mobile text, toy_id int references toys, qty int, status text, ordered_on date, delivery_by date", od) + table("help_topics", "question text, answer text", hp))


def eventhall(r):  # eighth pair: halls hired by the day, food packages per plate, decor add-ons, camel case and no declared keys
    ha = [(1, "Emerald Ballroom", 1, 600, 8500, 185000, "Yes", "Yes"), (2, "Pearl Banquet", 1, 250, 3600, 95000, "Yes", "No"), (3, "Garden Lawn", 2, 1000, 20000, 140000, "No", "Yes"), (4, "Sapphire Room", 2, 80, 1100, 32000, "Yes", "No")]
    si = [(1, "Whitefield Campus", "Bengaluru", "080-41200101", "Metro Gate 2, ITPL Road"), (2, "Hebbal Campus", "Bengaluru", "080-41200102", "Outer Ring Road")]
    me = [(1, "Silver Veg", "Veg", 650, 50), (2, "Gold Veg", "Veg", 950, 100), (3, "Silver Non Veg", "Non Veg", 850, 50), (4, "Royal Non Veg", "Non Veg", 1400, 100)]
    ad = [(1, "Floral Stage", "Decor", 45000), (2, "LED Wall", "Technical", 28000), (3, "DJ Console", "Technical", 18000), (4, "Balloon Arch", "Decor", 7500), (5, "Valet Parking", "Service", 12000)]
    bo = [(f"EV{900+i}", r.randint(1, 4), r.choice(["Wedding", "Birthday", "Conference"]), dt.date(2027, 1, 3) + dt.timedelta(days=i * 3), r.choice(["Harini Rao", "Dilip Shetty"]), f"92{r.randrange(10**8):08d}", r.choice(["Tentative", "Confirmed", "Cancelled"]), r.choice([25000, 50000])) for i in range(1, 12)]
    te = [("Advance", "Pay 25 percent of the hall rent to confirm a date."), ("Cancellation", "Cancel 30 days before the event for a full refund of the advance. After that the advance is not returned."), ("Outside catering", "Outside caterers are not allowed in the ballroom. They are allowed on the lawn for a fee of 20000."), ("Music", "Loud music must stop at 10 PM."), ("Alcohol", "Alcohol is allowed only with a one-day licence arranged by the host.")]
    return (table('"Halls"', '"HallId" int, "HallName" text, "CampusId" int, "MaxGuests" int, "AreaSqft" int, "DayRent" int, "AirConditioned" text, "StageIncluded" text', ha) + table('"Campuses"', '"CampusId" int, "CampusName" text, "City" text, "Telephone" text, "Address" text', si)
            + table('"FoodPackages"', '"PackageId" int, "PackageName" text, "Diet" text, "PricePerPlate" int, "MinPlates" int', me) + table('"AddOns"', '"AddOnId" int, "AddOnName" text, "Kind" text, "Charge" int', ad)
            + table('"HallBookings"', '"BookingRef" text, "HallId" int, "EventType" text, "EventDate" date, "HostName" text, "HostPhone" text, "BookingStatus" text, "AdvancePaid" int', bo) + table('"HouseTerms"', '"Topic" text, "Detail" text', te))


def pharmacy(r):  # ninth pair: medicines with a prescription flag, strips and stock per branch, lab tests, a generic noun inside brand names
    me = [(1, "Dolomed 650 Tablet", "Paracetamol", "Fever and Pain", "Strip of 15", 3250, False, True), (2, "Cofrelief Syrup", "Dextromethorphan", "Cough and Cold", "100 ml", 11800, False, True), (3, "Amoxiclear 500 Capsule", "Amoxicillin", "Antibiotic", "Strip of 10", 9640, True, True),
          (4, "Gluconil 500 Tablet", "Metformin", "Diabetes", "Strip of 20", 4400, True, True), (5, "Vitasun D3 Sachet", "Vitamin D3", "Vitamins", "Pack of 4", 14000, False, True), (6, "Acidease Gel", "Antacid", "Digestion", "200 ml", 13500, False, True),
          (7, "Painoff Spray", "Diclofenac", "Fever and Pain", "50 g", 18900, False, False), (8, "Babysoft Lotion", "Moisturiser", "Baby Care", "200 ml", 22500, False, True)]
    br = [(1, "Koramangala Pharmacy", "Bengaluru", "80 Feet Road", "08040007001", "07:00", "23:00", True), (2, "Salt Lake Pharmacy", "Kolkata", "Sector V", "03340007002", "08:00", "22:00", False), (3, "Anna Nagar Pharmacy", "Chennai", "2nd Avenue", "04440007003", "00:00", "23:59", True)]
    st = [(m[0], b, r.choice([0, 6, 18, 40])) for m in me for b in (1, 2, 3)]
    te = [(1, "Thyroid Profile", 45000, False, 24), (2, "Fasting Sugar", 9000, True, 6), (3, "Full Body Checkup", 199900, True, 48), (4, "Vitamin B12", 85000, False, 24)]
    od = [(f"RX{7000+i}", r.choice(["Gopal Hegde", "Mary Dsouza"]), f"91{r.randrange(10**8):08d}", r.randint(1, 8), r.randint(1, 3), r.choice(["Packed", "Out for Delivery", "Delivered"]), dt.date(2026, 12, 20) + dt.timedelta(days=r.randrange(5)), dt.date(2026, 12, 26) + dt.timedelta(days=r.randrange(4))) for i in range(1, 13)]
    fq = [("Prescription", "Upload a valid prescription for medicines that need one. Our pharmacist checks it before dispatch."), ("Returns", "Unopened medicines can be returned within 5 days. Cold-chain items cannot be returned."), ("Delivery", "Delivery within the city takes 3 hours and is free above 499. Below that it costs 35."), ("Sample collection", "A technician collects lab samples from home between 6 AM and 11 AM at no charge.")]
    return (table("medicines", "med_id int primary key, med_name text, salt text, used_for text, pack text, mrp_paise int, rx_required boolean, is_active boolean", me) + table("branches", "branch_id int primary key, branch_name text, city text, address text, contact_no text, opens time, closes time, home_delivery boolean", br)
            + table("branch_stock", "med_id int references medicines, branch_id int references branches, packs_left int", st) + table("lab_tests", "test_id int primary key, test_name text, price_paise int, fasting_needed boolean, report_hours int", te)
            + table("medicine_orders", "order_code text primary key, patient_name text, patient_phone text, med_id int references medicines, branch_id int references branches, order_status text, ordered_on date, expected_on date", od) + table("store_policies", "topic text, details text", fq))


def homestay(r):  # ninth pair: cottages with 0/1 flags, meals, activities with minimum ages, no declared keys
    co = [(1, "Cedar Cottage", "Manali", 2, 4, 5200, 1, 1, 0, "active"), (2, "River Hut", "Manali", 1, 2, 3400, 0, 1, 1, "active"), (3, "Pine Loft", "Kasol", 1, 3, 2900, 1, 0, 1, "active"), (4, "Orchard Villa", "Jibhi", 4, 10, 14500, 1, 1, 1, "active"), (5, "Stone House", "Jibhi", 2, 5, 4800, 0, 0, 0, "inactive")]
    ac = [(1, "River Rafting", "Manali", 1500, 14, 2), (2, "Village Walk", "Jibhi", 300, 0, 3), (3, "Paragliding", "Manali", 3200, 16, 1), (4, "Bonfire Night", "Kasol", 500, 0, 2)]
    ml = [("Breakfast", "Veg", 250), ("Lunch Thali", "Veg", 400), ("Trout Dinner", "Non Veg", 750), ("Dinner Thali", "Veg", 450)]
    ho = [("Manali", "Tashi Negi", 9805001101, "Old Manali Road"), ("Kasol", "Reema Thakur", 9805001102, "Near Parvati Bridge"), ("Jibhi", "Hari Chauhan", 9805001103, "Tirthan Road")]
    bk = [(5500 + i, r.randint(1, 4), r.choice(["Sonal Jain", "Peter Paul"]), f"90{r.randrange(10**8):08d}", dt.date(2026, 12, 27) + dt.timedelta(days=i), r.randint(1, 5), r.choice(["Confirmed", "Pending", "Cancelled"]), r.randint(0, 1)) for i in range(1, 11)]
    ru = [("Check-in and check-out", "Check in from 1 PM. Check out by 10 AM."), ("Cancellation", "Free cancellation up to 7 days before arrival. After that one night is charged."), ("Extra bed", "An extra mattress costs 600 a night."), ("Road access", "The last 300 metres to River Hut are on foot. Roads can close for snow in January.")]
    return (table("cottages", "cottage_id int, cottage_name text, village text, bedrooms int, sleeps int, rate_per_night int, has_wifi int, has_kitchen int, pets_allowed int, listing_status text", co) + table("activities", "activity_id int, activity_name text, village text, price_per_person int, min_age int, duration_hrs int", ac)
            + table("meals", "meal_name text, diet text, price int", ml) + table("village_offices", "village text, host_name text, contact_no bigint, address text", ho) + table("stays", "stay_no int, cottage_id int, guest_name text, guest_phone text, arrival_date date, nights int, stay_status text, paid int", bk) + table("guest_info", "heading text, info text", ru))


ALL = DEV + FIRST_CHECK + HELD_OUT + FOURTH + FIFTH + SIXTH + FINAL + GAPS + EIGHTH + NINTH


def build(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name in ALL:
        (out / f"{name}.sql").write_text(globals()[name](random.Random(f"seed-{name}")), encoding="utf8")
    return ALL


if __name__ == "__main__":
    print("wrote", ", ".join(build(Path(__file__).resolve().parent.parent / ".data" / "seed")))
