"""Replies for the reply check, over the made-up sample businesses: (database, what the customer wrote, queries, reply).
TRUE: every fact holds. FALSE: one believable mistake each. The check was adjusted on these, so passing them is not a measure of accuracy."""
CK="SELECT cake_name,flavour_group,price_paise/100.0 AS price,weight_grams,is_eggless,lead_time_hours,active FROM cakes WHERE "
CS="SELECT c.cake_name,o.outlet_name,o.city,s.pieces_left,c.price_paise/100.0 AS price FROM cake_stock s JOIN cakes c ON c.cake_id=s.cake_id JOIN outlets o ON o.outlet_id=s.outlet_id WHERE "
OU="SELECT outlet_name,city,street_address,contact_no,opens_at,closes_at,has_seating,is_open FROM outlets WHERE "
WS="SELECT workshop_name,fee_paise/100.0 AS fee,duration_hours,held_on FROM workshops"
CO="SELECT o.order_no,o.order_status,o.pickup_date,o.amount_paise/100.0 AS amount,c.cake_name,t.outlet_name FROM cake_orders o JOIN cakes c ON c.cake_id=o.cake_id JOIN outlets t ON t.outlet_id=o.outlet_id WHERE o.order_no="
BT="SELECT r.origin,r.destination,r.distance_km,r.travel_hours,b.bus_name,b.bus_type,b.charging_point,t.dep_time,t.arr_time,t.seats_left,f.fare_inr FROM trips t JOIN routes r ON r.route_id=t.route_id JOIN buses b ON b.bus_id=t.bus_id JOIN fares f ON f.trip_id=t.trip_id WHERE "
BP="SELECT k.pnr,k.booking_status,k.travel_date,k.seats_booked,r.origin,r.destination,t.dep_time,f.fare_inr FROM bookings k JOIN trips t ON t.trip_id=k.trip_id JOIN routes r ON r.route_id=t.route_id JOIN fares f ON f.trip_id=t.trip_id WHERE k.pnr="
CF="SELECT film_title,language,genre,runtime_min,certificate,viewer_rating FROM films"
SH="SELECT f.film_title,f.certificate,h.hall_name,s.show_date,s.start_time,s.seats_left FROM shows s JOIN films f ON f.film_id=s.film_id JOIN halls h ON h.hall_id=s.hall_id WHERE "
TC="SELECT class_name,price FROM ticket_classes"
SN="SELECT snack_name,size,price FROM snacks"
DI="SELECT d.dish_name,m.section_name,d.diet,d.spice_level,d.price FROM dishes d JOIN menu_sections m ON m.section_id=d.section_id WHERE "
DZ="SELECT o.outlet_name,z.zone,z.delivery_fee,z.delivery_minutes FROM delivery_zones z JOIN outlets o ON o.outlet_id=z.outlet_id"
DO="SELECT outlet_name,city,opens_at,closes_at,seats,has_parking FROM outlets"
EL="SELECT d.device_name,d.brand,d.device_type,d.screen_inches,o.colour,o.storage,o.price_inr FROM devices d JOIN device_options o ON o.device_code=d.device_code WHERE "
ES="SELECT d.device_name,o.colour,o.storage,o.price_inr,t.outlet_name,t.city,k.units FROM outlet_stock k JOIN device_options o ON o.option_id=k.option_id JOIN devices d ON d.device_code=o.device_code JOIN outlets t ON t.outlet_id=k.outlet_id WHERE "
EO="SELECT s.order_ref,s.ordered_on,s.order_state,s.delivery_due,d.device_name,d.device_type,o.colour,o.storage,o.price_inr,w.months FROM sales_orders s JOIN device_options o ON o.option_id=s.option_id JOIN devices d ON d.device_code=o.device_code JOIN warranty_terms w ON w.device_type=d.device_type WHERE s.order_ref="
HA='SELECT h."HallName",c."CampusName",h."MaxGuests",h."AreaSqft",h."DayRent",h."AirConditioned",h."StageIncluded" FROM "Halls" h JOIN "Campuses" c ON c."CampusId"=h."CampusId"'
FP='SELECT "PackageName","Diet","PricePerPlate","MinPlates" FROM "FoodPackages"'
AD='SELECT "AddOnName","Kind","Charge" FROM "AddOns"'
EB='SELECT b."BookingRef",b."EventType",b."EventDate",b."BookingStatus",b."AdvancePaid",h."HallName",h."DayRent" FROM "HallBookings" b JOIN "Halls" h ON h."HallId"=b."HallId" WHERE b."BookingRef"='
GP="SELECT plan_name,duration_months,fee,includes_personal_training FROM membership_plans"
GC="SELECT c.class_name,t.trainer_name,b.branch_name,c.weekday,c.start_time,c.duration_mins,c.capacity,c.seats_left FROM classes c JOIN trainers t ON t.trainer_id=c.trainer_id JOIN branches b ON b.branch_id=t.branch_id WHERE "
GB="SELECT branch_name,city,opens,closes FROM branches"
LR='SELECT g."GarmentName",s."ServiceName",r."Rate",s."TurnaroundHours" FROM "RateCard" r JOIN "Garments" g ON g."GarmentID"=r."GarmentID" JOIN "Services" s ON s."ServiceID"=r."ServiceID" WHERE '
LC='SELECT "CounterName","City","OpensAt","ClosesAt","WeeklyOff","Phone" FROM "Counters"'
LO='SELECT o."OrderNo",o."ReceivedOn",o."DueOn",o."Status",o."Amount",c."CounterName" FROM "LaundryOrders" o JOIN "Counters" c ON c."CounterID"=o."CounterID" WHERE o."OrderNo"='
LD='SELECT "Area","DeliveryCharge" FROM "DeliveryAreas"'
HC="SELECT cottage_name,village,bedrooms,sleeps,rate_per_night,has_wifi,has_kitchen,pets_allowed,listing_status FROM cottages WHERE "
HT="SELECT activity_name,village,price_per_person,min_age,duration_hrs FROM activities"
HM="SELECT meal_name,diet,price FROM meals"
HS="SELECT s.stay_no,s.arrival_date,s.nights,s.stay_status,s.paid,c.cottage_name,c.rate_per_night FROM stays s JOIN cottages c ON c.cottage_id=s.cottage_id WHERE s.stay_no="
PM="SELECT title,section,pet_type,retail_price,units_available FROM merchandise WHERE "
PS="SELECT service,price_rs,minutes FROM services"
PO="SELECT day,opens_at,closes_at FROM opening_hours"
PV="SELECT v.visit_no,v.visit_date,v.visit_status,s.service,s.price_rs,g.groomer FROM service_visits v JOIN services s ON s.service_id=v.service_id JOIN groomers g ON g.groomer_id=v.groomer_id WHERE v.visit_no="
RL="SELECT listing_code,title,locality,property_type,bedrooms,area_sqft,monthly_rent,deposit,furnished,pet_friendly,available_from FROM listings WHERE "
TP="SELECT p.package_code,p.package_title,d.place,p.days,p.cost_per_person,p.difficulty,p.meals_included,g.guide_name FROM tour_packages p JOIN destinations d ON d.dest_code=p.dest_code JOIN guides g ON g.guide_id=p.guide_id WHERE "
TD="SELECT p.package_title,x.departs_on,x.seats_remaining,p.cost_per_person,p.days FROM departures x JOIN tour_packages p ON p.package_code=x.package_code WHERE "
TY="SELECT t.toy_name,b.brand_name,t.toy_type,t.min_age,t.max_age,t.price_paise/100.0 AS price,t.discount_pct,t.needs_battery,t.is_active FROM toys t JOIN brands b ON b.brand_id=t.brand_id WHERE "
TS="SELECT t.toy_name,s.area,s.city,k.on_hand,t.price_paise/100.0 AS price FROM shop_stock k JOIN toys t ON t.toy_id=k.toy_id JOIN shops s ON s.shop_id=k.shop_id WHERE "
TV="SELECT e.title,s.area,e.event_date,e.start_time,e.fee_paise/100.0 AS fee FROM events e JOIN shops s ON s.shop_id=e.shop_id"
SHOP="SELECT area,city,address,open_time,close_time,contact_no,play_zone FROM shops"
TRUE=[
("bakery",["chocolate cakes?"],[CK+"flavour_group='Chocolate' AND active"],"We have three chocolate options: Chocolate Truffle (500 g) for Rs 650, Black Forest (1.5 kg) for Rs 999 and the Rum Ball Box (250 g) for Rs 180."),
("bakery",["Chocolate truffle camp corner me hai kya?"],[CS+"c.cake_name='Chocolate Truffle'"],"Nahi, Camp Corner mein Chocolate Truffle abhi khatam hai. Kothrud Outlet mein 2 aur Bandra Outlet mein 9 pieces hain, Rs 650 each."),
("bakery",["phone number of the bandra shop and timing"],[OU+"outlet_name='Bandra Outlet'"],"The Bandra Outlet is at 22 Hill Road, Mumbai. You can call 022 4111 0044, and it is open from 8:30 AM to 11 PM."),
("bakery",["When is the sourdough class?"],[WS],"Sourdough Weekend is on Saturday, 16 Jan 2027. It lasts 8 hours and costs Rs 3,200 per person."),
("bakery",["price of 2 red velvet and 1 pineapple cake"],[CK+"cake_name IN ('Red Velvet Cake','Pineapple Cake')"],"Two Red Velvet Cakes are Rs 1,799 and one Pineapple Cake is Rs 480, so the total is Rs 2,279."),
("bakery",["order 6105 kab milega"],[CO+"6105"],"Aapka order 6105 (Pineapple Cake) abhi Baking mein hai. Pickup 30 Dec ko Kothrud Outlet se hai, amount Rs 480."),
("bakery",["can I still cancel order 6102?"],[CO+"6102"],"Yes. Order 6102 is for pickup on 29 Dec, so cancel by 28 Dec, 24 hours before pickup, for a full refund of Rs 1,300."),
("bakery",["how early must I order a blueberry cheesecake"],[CK+"cake_name='Blueberry Cheesecake'"],"Please order the Blueberry Cheesecake 2 days (48 hours) ahead. It weighs 1 kg, costs Rs 1,200 and is not eggless."),
("busline",["pune to mumbai buses"],[BT+"r.origin='Pune' AND r.destination='Mumbai'"],"There are two buses from Pune to Mumbai. Royal Cruiser leaves at 7:00 AM for Rs 480 but is full, and City Hopper leaves at 3:00 PM for Rs 290 with 21 seats left."),
("busline",["goa ka ticket kitne ka hai aur kab nikalti hai"],[BT+"r.destination='Goa'"],"Pune se Goa ka fare Rs 1,100 hai. Night Rider (AC Sleeper) raat 9:30 baje nikalti hai aur subah 7:30 baje pahunchti hai, 12 seats bachi hain."),
("busline",["PNR4413 cancel karu to kitna wapas milega"],[BP+"'PNR4413'"],"PNR4413 mein 2 seats hain, total Rs 1,640. Departure se 12 ghante pehle cancel karne par 80% yaani Rs 1,312 wapas milenge."),
("busline",["extra luggage 22 kg cost?"],[],"You can carry 15 kg free. The extra 7 kg would cost Rs 70 at Rs 10 per kg."),
("busline",["fare for 3 people bangalore to mysore"],[BT+"r.destination='Mysuru'"],"Three seats from Bengaluru to Mysuru cost Rs 630, at Rs 210 each. The bus leaves at 10 AM and reaches by 1 PM."),
("busline",["which is cheaper to mumbai and by how much"],[BT+"r.destination='Mumbai'"],"City Hopper is cheaper at Rs 290, which is Rs 190 less than Royal Cruiser at Rs 480."),
("busline",["my booking PNR4410"],[BP+"'PNR4410'"],"PNR4410 is confirmed for 4 seats from Pune to Mumbai on 1 January 2027, leaving at 7 AM. The fare is Rs 1,920 in all."),
("cinema",["how long is monsoon express"],[CF+" WHERE film_title='Monsoon Express'"],"Monsoon Express runs for 138 minutes, that is 2 hours 18 minutes. It is a Hindi drama rated UA with a viewer rating of 4.3."),
("cinema",["Chhota Jasoos tickets today?"],[SH+"f.film_title='Chhota Jasoos'"],"Yes, Chhota Jasoos plays today, 27 Dec, at 11:15 AM on Screen 2 with 73 seats left. The 26 Dec show at 1 PM was sold out."),
("cinema",["2 recliners and a large caramel popcorn, total?"],[TC,SN],"2 Recliner tickets are Rs 1,300 and a large Caramel Popcorn is Rs 310, so the total is Rs 1,610."),
("cinema",["ticket prices"],[TC],"Regular is Rs 220, Premium is Rs 340 and Recliner is Rs 650."),
("cinema",["popcorn me kya kya hai"],[SN+" WHERE snack_name ILIKE '%popcorn%'"],"Do popcorn hain: Salted Popcorn (Large) Rs 260 aur Caramel Popcorn (Large) Rs 310. Salted wala Rs 50 sasta hai."),
("cinema",["parking for my car for 3 hours and refund fee for 4 tickets"],[],"Parking is Rs 50 for cars for the first 3 hours. If you refund 4 tickets, Rs 30 per ticket is kept, so Rs 120 in total."),
("cinema",["can my 16 year old watch Iron Harbour"],[CF+" WHERE film_title='Iron Harbour'"],"Sorry, no. Iron Harbour is rated A, so only viewers aged 18 or older can watch it. They should carry a photo ID."),
("diner",["veg starters?"],[DI+"m.section_name='Starters' AND d.diet='Veg'"],"We have two veg starters: Paneer Tikka (medium spicy) at Rs 280 and Hara Bhara Kebab (mild) at Rs 240."),
("diner",["2 butter chicken and 1 dal makhani delivered to viman nagar"],[DI+"d.dish_name IN ('Butter Chicken','Dal Makhani')",DZ+" WHERE z.zone='Viman Nagar'"],"2 Butter Chicken are Rs 920 and 1 Dal Makhani is Rs 320, which makes Rs 1,240. With the Rs 45 delivery fee to Viman Nagar the total is Rs 1,285, in about 45 minutes."),
("diner",["do you deliver to wakad"],[DZ],"Yes, Hinjewadi Express delivers to Wakad for Rs 35 in about 40 minutes."),
("diner",["outlets in pune open now? timings"],[DO+" WHERE city='Pune'"],"Both Pune outlets have parking. Koregaon Kitchen is open 11:30 AM to 11 PM with 70 seats, and Hinjewadi Express from 10 AM to 10 PM with 30 seats."),
("diner",["family feast details"],["SELECT deal_name,includes,deal_price,valid_until FROM deals"],"The Family Feast is Rs 1,899 for 2 starters, 3 mains and 2 desserts. It is valid until 15 Feb 2027."),
("diner",["lunch deal vs butter chicken + lassi"],["SELECT deal_name,includes,deal_price,valid_until FROM deals",DI+"d.dish_name IN ('Butter Chicken','Mango Lassi')"],"Butter Chicken with a Mango Lassi is Rs 600 separately. The Weekday Lunch Deal gives any main with a drink for Rs 399, so you save Rs 201."),
("diner",["birthday party for 20 people on 5 january"],[],"Yes, groups of 15 or more can book a private area. Please book two days ahead, so by 3 January."),
("diner",["what desserts do u have"],[DI+"m.section_name='Desserts'"],"We have Gulab Jamun for Rs. 120 and Chocolate Brownie for Rs. 210. Both are vegetarian."),
("electronics",["nimbus x2 price"],[EL+"d.device_name='Nimbus X2'"],"The Nimbus X2 is Rs 24,999 for 128 GB and Rs 28,999 for 256 GB. Both come in Black and Blue."),
("electronics",["TitanBook pro 1tb price and stock"],[ES+"d.device_name='TitanBook Pro' AND o.storage='1 TB'"],"The TitanBook Pro 1 TB in Grey is Rs 1,34,900. Banjara Hills has 9 units; MG Road and Anna Nagar have none."),
("electronics",["titanbook kitne ka hai"],[EL+"d.device_name='TitanBook Pro'"],"TitanBook Pro 512 GB Rs 1,18,900 ka hai, yaani lagbhag Rs. 1.19 lakh, aur 1 TB Rs 1,34,900 ka."),
("electronics",["any phone under 15k"],[EL+"d.device_type='Smartphone' AND o.price_inr<15000"],"Yes, the Nimbus Lite 64 GB is Rs 13,499, which is under 15k. It has a 6.1 inch screen and comes in Black and Green."),
("electronics",["clearview 55 in bangalore?"],[ES+"d.device_name='ClearView 55'"],"MG Road in Bengaluru has none left, but Banjara Hills in Hyderabad has 5 and Anna Nagar in Chennai has 2. It costs Rs 46,990."),
("electronics",["SO-4012 warranty till when"],[EO+"'SO-4012'"],"Your Zenbook Air 14 (order SO-4012) was delivered by 17 Dec 2026. Laptops have a 24 month warranty, so it is covered until December 2028."),
("electronics",["difference between 43 and 55 inch tv"],[EL+"d.device_type='Television'"],"The ClearView 43 is Rs 29,990 and the ClearView 55 is Rs 46,990, so the bigger one costs Rs 17,000 more."),
("electronics",["mg road store phone and hours"],["SELECT outlet_name,city,contact_phone,hours FROM outlets WHERE outlet_name='MG Road'"],"The MG Road store in Bengaluru is open 10 AM to 9 PM. The number is 080 4000 1000."),
("electronics",["laptops you have"],[EL+"d.device_type='Laptop'"],"We have two laptops: the Asura Zenbook Air 14 (Silver, 512 GB) at Rs 72,990, and the Titan TitanBook Pro at Rs 1,18,900 for 512 GB or Rs 1,34,900 for 1 TB."),
("eventhall",["hall for 500 guests"],[HA+' WHERE h."MaxGuests">=500'],"Two halls fit 500 guests: Emerald Ballroom for up to 600 at Rs 1,85,000 a day, and Garden Lawn for up to 1,000 at Rs 1,40,000 a day."),
("eventhall",["advance for emerald ballroom"],[HA+""" WHERE h."HallName"='Emerald Ballroom'"""],"The Emerald Ballroom is Rs 1,85,000 a day. The advance is 25% of the rent, which is Rs 46,250."),
("eventhall",["gold veg for 200 people"],[FP+""" WHERE "PackageName"='Gold Veg'"""],"Gold Veg is Rs 950 per plate, so 200 plates come to Rs 1.9 lakh. The minimum is 100 plates."),
("eventhall",["cheapest hall?"],[HA+' ORDER BY h."DayRent" LIMIT 1'],"The Sapphire Room at Hebbal Campus is the cheapest at Rs 32,000 (32k) a day. It holds up to 80 guests and is air conditioned."),
("eventhall",["LED wall and DJ cost together"],[AD+""" WHERE "Kind"='Technical'"""],"The LED Wall is Rs 28,000 and the DJ Console is Rs 18,000, so both together are Rs 46,000."),
("eventhall",["cancel EV905 refund?"],[EB+"'EV905'"],"EV905 is on 18 Jan 2027, which is only 22 days away. A refund needs 30 days' notice, so the Rs 25,000 advance would not be returned."),
("eventhall",["veg khana kitne ka hai"],[FP+""" WHERE "Diet"='Veg'"""],"Silver Veg Rs 650 per plate hai (kam se kam 50 plates) aur Gold Veg Rs 950 per plate (kam se kam 100 plates)."),
("gym",["plans"],[GP],"Monthly Basic is Rs 1,999, Quarterly Plus is Rs 5,299 for 3 months, Half Yearly Plus is Rs 9,499 for 6 months and Annual Elite is Rs 16,999 for a year. The last two include personal training."),
("gym",["annual plan per month kitna padega"],[GP+" WHERE plan_name='Annual Elite'"],"Annual Elite Rs 16,999 ka hai, yaani mahine ka lagbhag Rs 1,417. Personal training bhi included hai."),
("gym",["zumba classes?"],[GC+"c.class_name ILIKE '%zumba%'"],"There are two: Zumba Party with Ritika Sen on Monday at 7:15 PM with 3 seats left, and Evening Zumba with Maria Dsouza on Monday at 7:30 AM with 4 seats left."),
("gym",["how much do I save on annual vs monthly"],[GP+" WHERE plan_name IN ('Monthly Basic','Annual Elite')"],"Twelve months of Monthly Basic would cost Rs 23,988. Annual Elite is Rs 16,999, so you save Rs 6,989."),
("gym",["koramangala timings"],[GB+" WHERE branch_name='Koramangala'"],"The Koramangala gym in Bengaluru is open from 5:30 AM to 11 PM."),
("gym",["yoga for beginners?"],[GC+"c.class_name ILIKE '%yoga%'"],"Sunrise Yoga is on Wednesday at 7:30 AM for 45 minutes with 6 seats left. Power Yoga is on Thursday at 7:15 PM for 75 minutes with 9 seats left."),
("gym",["is kickboxing half full"],[GC+"c.class_name='Kickboxing Basics'"],"Kickboxing Basics on Saturday has 4 of 20 seats left, so 16 are taken, which is 80% full."),
("laundry",["2 shirts wash and iron"],[LR+"""g."GarmentName"='Shirt' AND s."ServiceName"='Wash and Iron'"""],"Wash and Iron is Rs 35 per shirt, so 2 shirts cost Rs 70. They will be ready in 48 hours, that is 2 days."),
("laundry",["saree rates"],[LR+"""g."GarmentName"='Saree'"""],"For a saree, Wash and Iron is Rs 120, Dry Cleaning is Rs 260 and Steam Press is Rs 70."),
("laundry",["express dry cleaning for a suit?"],[LR+"""g."GarmentName"='Suit 2 Piece'"""],"Yes. Dry Cleaning for a 2 piece suit is Rs 420, and express costs double, so Rs 840, ready in 12 hours."),
("laundry",["kothrud number and weekly off"],[LC+""" WHERE "CounterName"='Kothrud Counter'"""],"Kothrud Counter is open 9 AM to 8 PM and closed on Tuesday. The phone number is 020-4455661."),
("laundry",["order 8809 ready?"],[LO+"8809"],"Haan, order 8809 Andheri Counter par ready hai. Amount Rs 380 hai aur due date 30 Dec thi."),
("laundry",["lehenga damaged, how much will you pay"],[LR+"""g."GarmentName"='Lehenga' AND s."ServiceName"='Dry Cleaning'"""],"We pay up to 5 times the cleaning charge. Dry Cleaning a lehenga is Rs 850, so that is up to Rs 4,250."),
("laundry",["3 curtains dry clean + delivery to warje"],[LR+"""g."GarmentName"='Curtain Panel' AND s."ServiceName"='Dry Cleaning'""",LD],"3 Curtain Panels at Rs 210 each are Rs 630. Delivery to Warje is Rs 60, so you pay Rs 690 in total."),
("homestay",["pet friendly cottages"],[HC+"pets_allowed=1 AND listing_status='active'"],"Three cottages allow pets: River Hut in Manali at Rs 3,400, Pine Loft in Kasol at Rs 2,900 and Orchard Villa in Jibhi at Rs 14,500 per night."),
("homestay",["cedar cottage for 3 nights with extra bed"],[HC+"cottage_name='Cedar Cottage'"],"Cedar Cottage is Rs 5,200 a night, so 3 nights are Rs 15,600. An extra mattress is Rs 600 a night, so Rs 1,800 more, which makes Rs 17,400."),
("homestay",["rafting for 4 people"],[HT+" WHERE activity_name='River Rafting'"],"River Rafting is Rs 1,500 per person, so 4 people pay Rs 6,000. It takes about 2 hours and the minimum age is 14."),
("homestay",["breakfast aur dinner dono ka kitna"],[HM],"Breakfast Rs 250 aur Dinner Thali Rs 450 hai, dono milakar Rs 700 per person."),
("homestay",["stay 5506 check out date"],[HS+"5506"],"Your stay 5506 at Cedar Cottage is confirmed from 2 Jan for 3 nights, so you check out on 5 Jan by 10 AM. Rs 15,600 is still to be paid."),
("homestay",["split orchard villa between 10"],[HC+"cottage_name='Orchard Villa'"],"Orchard Villa sleeps 10 at Rs 14,500 a night, so it works out to Rs 1,450 per person."),
("petshop",["dog food price"],[PM+"pet_type='Dog' AND section='Food'"],"Puppy Kibble is Rs 1,250 and we have 40 in stock."),
("petshop",["neem shampoo hai?"],[PM+"section='Hygiene'"],"Neem Shampoo (Rs 425) abhi stock mein nahi hai. Bath and Dry ya grooming ke liye aap shop par aa sakte hain."),
("petshop",["are you open tomorrow?"],[PO],"Tomorrow is Monday, 28 December, and we are closed. We open again on Tuesday from 10 AM to 7 PM."),
("petshop",["full grooming duration and price"],[PS+" WHERE service='Full Grooming'"],"Full Grooming costs Rs 1,499 and takes 90 minutes, about an hour and a half (1.5 hours)."),
("petshop",["nail trim + bath cost"],[PS+" WHERE service IN ('Nail Trim','Bath and Dry')"],"Nail Trim is Rs 249 and Bath and Dry is Rs 699, so together Rs 948. Both take about 1 hour in total."),
("petshop",["appointment 217"],[PV+"217"],"Visit 217 is a Vet Consultation with Bharat Solanki on Friday, 8 Jan 2027. It is scheduled and costs Rs 600."),
("realty",["2 bhk in baner"],[RL+"locality='Baner' AND bedrooms=2"],"Green Park 2BHK in Baner is Rs 27,500 a month with a deposit of Rs 80,000. It is 980 sq ft, furnished, and available from 15 Jan 2027."),
("realty",["move in cost for P-101"],[RL+"listing_code='P-101'"],"For Sunrise Heights 1BHK the first month is Rs 18,500, the deposit is Rs 50,000 and brokerage is 15 days of rent, which is Rs 9,250. That adds up to Rs 77,750."),
("realty",["flats under 30k"],[RL+"monthly_rent<30000 ORDER BY monthly_rent"],"There are three homes under Rs 30,000: Metro Studio in Hadapsar at Rs 12,000, Sunrise Heights 1BHK in Baner at Rs 18,500 and Green Park 2BHK in Baner at Rs 27,500 a month."),
("realty",["villas?"],[RL+"property_type='Villa'"],"Lakeview Villa in Aundh is Rs 95,000 a month with a Rs 3 lakh deposit, free from 1 Feb. Hillside Bungalow in Kothrud is Rs 68,000 with a Rs 2 lakh deposit, free from 1 March."),
("realty",["orchid residency deposit kitne mahine ka hai"],[RL+"title ILIKE 'Orchid%'"],"Orchid Residency 3BHK ka rent Rs 41,000 hai aur deposit Rs 1,20,000, yaani karib 3 mahine ka rent."),
("tours",["group of 10 for munnar"],[TP+"d.place='Munnar'"],"Munnar Tea Trails is Rs 13,900 per person for 4 days. Groups of 8 or more get 5% off, so 10 people pay Rs 1,32,050 instead of Rs 1,39,000."),
("tours",["hampi dates"],[TD+"p.package_title='Hampi Heritage Walk' ORDER BY x.departs_on"],"Hampi Heritage Walk leaves on 6 Jan (11 seats), 11 Feb (12 seats) and 2 March (4 seats). It costs Rs 9,800 per person."),
("tours",["spiti trips compare"],[TP+"d.place='Spiti Valley'"],"Spiti Winter Expedition is 8 days, hard, at Rs 34,500. Spiti Road Trip is 6 days, moderate, at Rs 26,800. Both include meals and are led by Lobsang Negi."),
("tours",["scuba with insurance for 2"],[TP+"p.package_title='Havelock Scuba Week'"],"Havelock Scuba Week is Rs 41,200 per person. With insurance at Rs 600 each it is Rs 41,800 per person, so Rs 83,600 for two."),
("tours",["last date to cancel munnar 17 feb for refund"],[TD+"p.package_title='Munnar Tea Trails'"],"For the 17 February departure, cancel by 2 February, 15 days before, to get 90% back. That is Rs 12,510 of the Rs 13,900."),
("toystore",["fire station price after discount"],[TY+"t.toy_name='City Fire Station'"],"The Brickly City Fire Station is Rs 3,299 with 10% off, so you pay Rs 2,969.10. It suits ages 6 to 12."),
("toystore",["junior chemistry lab stock"],[TS+"t.toy_name='Junior Chemistry Lab'"],"Yes. Indiranagar has 8 Junior Chemistry Lab kits, and Phoenix Mall and Jubilee Hills have 4 each. The price is Rs 1,899."),
("toystore",["sleepy bear in chennai?"],[TS+"t.toy_name='Sleepy Bear'"],"Phoenix Mall in Chennai has none left, but Indiranagar and Jubilee Hills have 8 each. It costs Rs 799."),
("toystore",["puzzle with gift wrap"],[TY+"t.toy_type='Puzzles'"],"The World Map Puzzle is Rs 599 with 5% off, so Rs 569.05. Gift wrapping is Rs 49 as the order is under Rs 999, making Rs 618.05."),
("toystore",["jubilee hills contact and hours"],[SHOP+" WHERE area='Jubilee Hills'"],"The Jubilee Hills shop is at Road No. 36, Hyderabad, open 10:30 AM to 9:30 PM. Call 040-4512-0033. It has a play zone."),
("toystore",["any events in january"],[TV],"Brick Building Day is on 10 Jan at 11 AM at Indiranagar and is free. Chess for Beginners is on 17 Jan at 4 PM at Jubilee Hills for Rs 299."),
("toystore",["2 sky hopper drones delivered"],[TY+"t.toy_name='Sky Hopper Drone'"],"2 Sky Hopper Drones are Rs 8,998. Delivery is Rs 79 and takes 2 days, so the total is Rs 9,077."),
]
FALSE=[
("bakery",["chocolate cakes?"],[CK+"flavour_group='Chocolate' AND active"],"We have Chocolate Truffle for Rs 999, Black Forest for Rs 650 and the Rum Ball Box for Rs 180."),
("bakery",["bandra timing"],[OU+"outlet_name='Bandra Outlet'"],"The Bandra Outlet is open from 8:30 AM to 11:30 PM."),
("bakery",["bandra number"],[OU+"outlet_name='Bandra Outlet'"],"You can call the Bandra Outlet on 022 4111 0055."),
("bakery",["When is the sourdough class?"],[WS],"Sourdough Weekend is on 9 Jan 2027 and costs Rs 3,200."),
("bakery",["stock of black forest"],[CS+"c.cake_name='Black Forest'"],"Black Forest is available: Kothrud Outlet has 9, Camp Corner has 9 and Bandra Outlet has 27."),
("busline",["pune to mumbai buses"],[BT+"r.origin='Pune' AND r.destination='Mumbai'"],"Royal Cruiser leaves at 7:00 PM for Rs 480 and City Hopper leaves at 3:00 PM for Rs 290."),
("busline",["goa bus"],[BT+"r.destination='Goa'"],"Night Rider to Goa costs Rs 1,100 and has 27 seats left."),
("busline",["my booking PNR4410"],[BP+"'PNR4410'"],"PNR4411 is confirmed for 4 seats from Pune to Mumbai on 1 January 2027."),
("busline",["extra luggage 22 kg cost?"],[],"You can carry 15 kg free. The extra 7 kg would cost Rs 90."),
("cinema",["how long is monsoon express"],[CF+" WHERE film_title='Monsoon Express'"],"Monsoon Express runs for 138 minutes, that is 2 hours 38 minutes."),
("cinema",["ticket prices"],[TC],"Regular is Rs 220, Premium is Rs 650 and Recliner is Rs 340."),
("cinema",["Chhota Jasoos show today"],[SH+"f.film_title='Chhota Jasoos'"],"Chhota Jasoos plays today, 27 Dec, at 1 PM with 73 seats left."),
("cinema",["kadal paatu time"],[SH+"f.film_title='Kadal Paatu'"],"Kadal Paatu starts at 6:40 PM on Screen 1 with 102 seats left."),
("diner",["veg starters?"],[DI+"m.section_name='Starters' AND d.diet='Veg'"],"We have Paneer Tikka at Rs 240 and Hara Bhara Kebab at Rs 280."),
("diner",["desserts"],[DI+"m.section_name='Desserts'"],"We have Gulab Jamun for Rs 120, Chocolate Brownie for Rs 210 and Rasmalai for Rs 140."),
("diner",["do you deliver to wakad"],[DZ],"Yes, Hinjewadi Express delivers to Wakad for Rs 45 in about 40 minutes."),
("diner",["birthday party for 20 people on 5 january"],[],"Yes, groups of 15 or more can book a private area. Please book three days ahead."),
("electronics",["nimbus x2 price"],[EL+"d.device_name='Nimbus X2'"],"The Nimbus X2 is Rs 28,999 for 128 GB and Rs 24,999 for 256 GB."),
("electronics",["clearview 55 stock"],[ES+"d.device_name='ClearView 55'"],"Banjara Hills has 2 and Anna Nagar has 5 of the ClearView 55."),
("electronics",["titanbook 1tb"],[EL+"d.device_name='TitanBook Pro' AND o.storage='1 TB'"],"The TitanBook Pro 1 TB costs about Rs. 1.53 lakh."),
("electronics",["SO-4012 status"],[EO+"'SO-4012'"],"Your Zenbook Air 14 was ordered on 13 Dec 2026 and delivered by 19 Dec 2026."),
("eventhall",["advance for emerald ballroom"],[HA+""" WHERE h."HallName"='Emerald Ballroom'"""],"The advance is 25% of the rent, which is Rs 42,650."),
("eventhall",["cheapest hall?"],[HA+' ORDER BY h."DayRent" LIMIT 1'],"The Sapphire Room is the cheapest at 35k a day."),
("eventhall",["dj price"],[AD],"The DJ Console is Rs 28,000."),
("eventhall",["music till when"],[],"Loud music must stop at 11 PM."),
("gym",["plans"],[GP],"Monthly Basic is Rs 1,999, Quarterly Plus is Rs 9,499 and Half Yearly Plus is Rs 5,299."),
("gym",["zumba party time"],[GC+"c.class_name='Zumba Party'"],"Zumba Party is on Monday at 7:15 AM with 3 seats left."),
("gym",["core strength trainer"],[GC+"c.class_name='Core Strength'"],"Core Strength is on Tuesday at 6:30 AM with Ritika Mehta."),
("laundry",["saree rates"],[LR+"""g."GarmentName"='Saree'"""],"For a saree, Wash and Iron is Rs 260 and Dry Cleaning is Rs 120."),
("laundry",["2 shirts wash and iron"],[LR+"""g."GarmentName"='Shirt' AND s."ServiceName"='Wash and Iron'"""],"2 shirts cost Rs 75 for Wash and Iron."),
("laundry",["order 8809"],[LO+"8809"],"Order 8809 is ready at Andheri Counter. It was received on 22 Dec and is due on 28 Dec."),
("homestay",["pet friendly cottages"],[HC+"pets_allowed=1 AND listing_status='active'"],"River Hut is Rs 2,900 and Pine Loft is Rs 3,400 per night."),
("homestay",["check out time"],[],"Check in is from 1 PM and check out is by 11 AM."),
("homestay",["stay 5506"],[HS+"5506"],"Your stay 5506 is from 2 Jan for 3 nights, so you check out on 6 Jan."),
("petshop",["nail trim + bath cost"],[PS+" WHERE service IN ('Nail Trim','Bath and Dry')"],"Nail Trim is Rs 249 and Bath and Dry is Rs 699, so together Rs 958."),
("petshop",["friday hours"],[PO],"On Friday we are open from 10 AM to 9 PM."),
("petshop",["dog bed stock"],[PM+"title='Orthopedic Pet Bed'"],"The Orthopedic Pet Bed is Rs 2,899 and we have 12 left."),
("realty",["2 bhk in baner"],[RL+"locality='Baner'"],"Green Park 2BHK in Baner is Rs 27,500 a month with a deposit of Rs 50,000."),
("realty",["villas?"],[RL+"property_type='Villa'"],"Lakeview Villa is Rs 95,000 a month with a Rs 4 lakh deposit."),
("tours",["group of 10 for munnar"],[TP+"d.place='Munnar'"],"Munnar Tea Trails is Rs 13,900 per person, so with 5% off 10 people pay Rs 1,23,050."),
("tours",["hampi dates"],[TD+"p.package_title='Hampi Heritage Walk' ORDER BY x.departs_on"],"Hampi Heritage Walk leaves on 6 Jan with 12 seats and 11 Feb with 11 seats."),
("tours",["spiti guide"],[TP+"d.place='Spiti Valley'"],"Both Spiti trips are led by Tenzin Negi."),
("toystore",["fire station price after discount"],[TY+"t.toy_name='City Fire Station'"],"The City Fire Station is Rs 3,299 with 15% off."),
("toystore",["sleepy bear in chennai?"],[TS+"t.toy_name='Sleepy Bear'"],"Phoenix Mall in Chennai has 8 Sleepy Bears at Rs 799."),
("toystore",["jubilee hills hours"],[SHOP+" WHERE area='Jubilee Hills'"],"The Jubilee Hills shop is open 10:30 AM to 9 PM."),
("bakery",["order 6102 kab ready hoga"],[CO+"6102"],"Order 6102 will be ready on Thursday, 31 December."),
("bakery",["order 6105"],[CO+"6105"],"Your order 6105 can be picked up tomorrow, 28 December, at Kothrud Outlet."),
("electronics",["SO-4012 warranty"],[EO+"'SO-4012'"],"Your Zenbook Air 14 has a 6 month warranty."),
("electronics",["SO-4012 warranty"],[EO+"'SO-4012'"],"Your Zenbook Air 14 has a 2 month warranty."),
]
