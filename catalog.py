"""Product catalogue definition shared by the data generator and the seller portal."""
CATEGORIES = ["Electronics", "Mobiles & Accessories", "Fashion", "Home & Kitchen", "Books", "Beauty", "Sports"]
COLORS = {"Black": "#262a31", "Navy Blue": "#1f3a68", "Forest Green": "#2f6b4f", "Crimson Red": "#b3262e", "Slate Grey": "#6b7685",
          "Ocean Blue": "#2b7bbd", "Mustard": "#d9a21b", "Rose Pink": "#d96c8e", "Pearl White": "#e6e9ed"}
BRANDS = {"Electronics": ["Sonara", "Veloce", "Nordik", "Pulsar"], "Mobiles & Accessories": ["Orbyt", "Nexa", "Kyro", "Voltix"],
          "Fashion": ["Urbane", "Threadly", "Stride", "Linen & Co"], "Home & Kitchen": ["Hearthly", "Kitchenova", "Aurelia", "Brewmate"],
          "Books": ["Bluebird Press", "Orient Pages", "Lakshya Books"], "Beauty": ["Veda Botanics", "Glowra", "Dermalux", "Petal & Co"],
          "Sports": ["Apex", "Gripforce", "KickOn", "Endura"]}
# (category, product type, image kind, min price, max price, specs separated by |)
TYPES = [
 ("Electronics", "Wireless Earbuds with Mic", "earbuds", 799, 3999, "Bluetooth 5.3|Up to 40 hours playback|IPX5 sweat resistant|Type-C fast charging|Touch controls"),
 ("Electronics", "Portable Bluetooth Speaker", "speaker", 999, 5999, "20W stereo output|12 hours playtime|IPX7 waterproof|Dual pairing|Built-in microphone"),
 ("Electronics", "Smart Watch with AMOLED Display", "watch", 1499, 7999, "1.8 inch AMOLED|SpO2 and heart rate|7-day battery|100+ sports modes|Bluetooth calling"),
 ("Electronics", "Power Bank 20000mAh", "powerbank", 999, 2499, "20000mAh Li-polymer|22.5W fast charging|Dual output|LED indicator|BIS certified"),
 ("Electronics", "Over-Ear Wireless Headphones", "headphones", 1299, 6999, "40mm drivers|Active noise cancellation|50 hours playback|Foldable design|Wired and wireless"),
 ("Mobiles & Accessories", "5G Smartphone 8GB RAM 128GB", "phone", 11999, 34999, "6.7 inch 120Hz display|50MP camera|5000mAh battery|8GB + 128GB|Dual 5G SIM"),
 ("Mobiles & Accessories", "65W Fast Charger with Cable", "charger", 699, 1999, "65W GaN technology|USB-C Power Delivery|Over-heat protection|1.5m braided cable|Universal compatibility"),
 ("Fashion", "Men's Cotton Round Neck T-Shirt", "tshirt", 399, 1299, "100% combed cotton|Regular fit|Machine washable|Round neck|Half sleeve"),
 ("Fashion", "Men's Slim Fit Stretch Jeans", "jeans", 899, 2999, "98% cotton, 2% elastane|Slim fit|Mid rise|5-pocket styling|Machine wash"),
 ("Fashion", "Unisex Hooded Sweatshirt", "hoodie", 999, 2799, "Fleece lined|Kangaroo pocket|Regular fit|Adjustable hood|Ribbed cuffs"),
 ("Fashion", "Men's Running Shoes", "sneaker", 1299, 4999, "Breathable mesh upper|EVA midsole|Anti-skid outsole|Lace-up closure|Lightweight"),
 ("Home & Kitchen", "Stainless Steel Pressure Cooker 5L", "cooker", 1199, 3499, "Induction base|5 litre capacity|ISI marked|Safety valve|Cool-touch handles"),
 ("Home & Kitchen", "Mixer Grinder 750W with 3 Jars", "mixer", 2199, 5499, "750W motor|3 stainless steel jars|3-speed control|Overload protection|2-year warranty"),
 ("Home & Kitchen", "Insulated Steel Water Bottle 1L", "bottle", 399, 1299, "Double wall vacuum|Hot 12h / Cold 24h|BPA free|Leak proof lid|1 litre"),
 ("Home & Kitchen", "LED Study Table Lamp", "lamp", 499, 1799, "3 colour modes|Touch dimmer|Flexible arm|USB powered|Eye-care LED"),
 ("Home & Kitchen", "Electric Kettle 1.5L", "kettle", 599, 1899, "1500W fast boil|Auto shut-off|Stainless steel body|Boil-dry protection|Cordless base"),
 ("Beauty", "Vitamin C Face Serum 30ml", "serum", 299, 1199, "10% Vitamin C|For all skin types|Paraben free|Dermatologically tested|30 ml"),
 ("Beauty", "Matte Liquid Lipstick", "lipstick", 249, 899, "Long-wear matte finish|Transfer proof|Enriched with Vitamin E|Cruelty free|4 ml"),
 ("Beauty", "Foaming Face Wash 150ml", "tube", 149, 599, "Deep cleansing|Soap free|Suitable for daily use|Oil control|150 ml"),
 ("Beauty", "Ceramide Moisturising Cream 100g", "jar", 349, 1299, "Ceramide + Hyaluronic acid|24h hydration|Non-greasy|Fragrance free|100 g"),
 ("Sports", "Anti-Skid Yoga Mat 6mm", "yogamat", 399, 1599, "6mm thick NBR|Anti-skid surface|Carry strap included|183 x 61 cm|Moisture resistant"),
 ("Sports", "Adjustable Dumbbell Set 20kg", "dumbbell", 1299, 3999, "Adjustable 2-10 kg per hand|Anti-slip grip|Rust resistant|Includes 4 plates|Storage tray"),
 ("Sports", "Match Football Size 5", "football", 399, 1499, "Size 5|Machine stitched|Water resistant PU|Butyl bladder|Training and match use"),
 ("Sports", "Kashmir Willow Cricket Bat", "bat", 699, 3499, "Kashmir willow|Short handle|Pre-knocked|Rubber grip|Full size"),
]
BOOKS = [("The Data Analyst's Handbook", "R. Menon", 449), ("SQL for Business Decisions", "A. Kapoor", 399), ("Statistics Made Simple", "S. Iyer", 349),
         ("Python for Everyday Analysis", "N. Verma", 499), ("Storytelling with Dashboards", "P. Nair", 599), ("Machine Learning in Practice", "K. Rao", 699),
         ("Mathematics for Data Science", "V. Joshi", 549), ("The Startup Playbook", "T. Bose", 299), ("Mindful Mornings", "D. Sen", 249),
         ("A Short History of Trade", "M. Pillai", 379), ("Everyday Indian Cooking", "L. Reddy", 429), ("Wings of the Himalaya", "H. Rawat", 325)]
KIND_BY_TYPE = {t[1]: t[2] for t in TYPES}
KIND_BY_TYPE["Book"] = "book"
CATEGORY_BY_TYPE = {t[1]: t[0] for t in TYPES}
CATEGORY_BY_TYPE["Book"] = "Books"
AFFINITY = {"Wireless Earbuds with Mic": ["Power Bank 20000mAh"], "5G Smartphone 8GB RAM 128GB": ["65W Fast Charger with Cable", "Wireless Earbuds with Mic"],
            "Men's Slim Fit Stretch Jeans": ["Men's Cotton Round Neck T-Shirt"], "Stainless Steel Pressure Cooker 5L": ["Mixer Grinder 750W with 3 Jars"],
            "Vitamin C Face Serum 30ml": ["Ceramide Moisturising Cream 100g", "Foaming Face Wash 150ml"], "Anti-Skid Yoga Mat 6mm": ["Adjustable Dumbbell Set 20kg"],
            "Men's Running Shoes": ["Insulated Steel Water Bottle 1L"], "Smart Watch with AMOLED Display": ["Wireless Earbuds with Mic"]}
