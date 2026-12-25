"""Generated sample businesses. Every row is invented by this script with a fixed random seed.

Each database uses its own naming style on purpose. Some leave out foreign keys, some store numbers
or dates as text, because data loaded from spreadsheets often looks like that.
DEV databases were used while building the bot. FIRST_CHECK databases were
unseen for the first held-out run and then used for fixes. HELD_OUT databases were written after that.
"""
import datetime as dt
import random
from pathlib import Path

DEV = ["furniture", "clinic", "hotel", "gym", "carparts", "courses", "grocer"]
FIRST_CHECK = ["tours", "petshop", "electronics", "salon"]
HELD_OUT = ["library", "carrental"]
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


def library(r):  # final held out: copies per branch, loans, membership tiers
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


def carrental(r):  # final held out: camel case, text prices, no keys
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


def build(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name in DEV + FIRST_CHECK + HELD_OUT:
        (out / f"{name}.sql").write_text(globals()[name](random.Random(f"seed-{name}")), encoding="utf8")
    return DEV + FIRST_CHECK + HELD_OUT


if __name__ == "__main__":
    print("wrote", ", ".join(build(Path(__file__).resolve().parent.parent / ".data" / "seed")))
