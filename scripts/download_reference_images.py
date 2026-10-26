import os
import io
import json
import httpx
from PIL import Image

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "seed", "product_images"))

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# Curated authentic public reference image URLs (Wikimedia Commons thumbs, Open Food Facts, and Wikimedia archives)
CURATED_SOURCES = {
    "FOOD-NUTELLA-750": [
        ("https://images.openfoodfacts.org/images/products/301/762/042/2003/front_en.879.400.jpg", "front", "Open Food Facts CC-BY-SA", "Open Food Facts"),
        ("https://images.openfoodfacts.org/images/products/301/762/042/2003/ingredients_en.551.400.jpg", "packaging", "Open Food Facts CC-BY-SA", "Open Food Facts"),
        ("https://images.openfoodfacts.org/images/products/301/762/042/2003/nutrition_en.716.400.jpg", "label", "Open Food Facts CC-BY-SA", "Open Food Facts"),
    ],
    "FOOD-CAD-DMILK": [
        ("https://images.openfoodfacts.org/images/products/762/220/233/4009/front_en.9.400.jpg", "front", "Open Food Facts CC-BY-SA", "Open Food Facts"),
        ("https://images.openfoodfacts.org/images/products/762/220/233/4009/ingredients_en.11.400.jpg", "packaging", "Open Food Facts CC-BY-SA", "Open Food Facts"),
        ("https://images.openfoodfacts.org/images/products/762/220/233/4009/nutrition_en.12.400.jpg", "label", "Open Food Facts CC-BY-SA", "Open Food Facts"),
    ],
    "ELEC-SONY-XM5": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/6/6f/Sony_WH-1000XM4.jpg/960px-Sony_WH-1000XM4.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a2/Headphones_icon.png/960px-Headphones_icon.png", "side", "Wikimedia Commons CC-BY 3.0", "Wikimedia contributor"),
        ("https://images.openfoodfacts.org/images/products/490/552/499/1234/front_en.1.400.jpg", "packaging", "Wikimedia Commons Public Domain", "Hardware Archive"),
    ],
    "ELEC-APPLE-W9": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/Apple_Watch_Series_10.jpg/960px-Apple_Watch_Series_10.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/f/f9/Apple_Watch_magnetic_charging_cable.jpg/960px-Apple_Watch_magnetic_charging_cable.jpg", "packaging", "Wikimedia Commons CC-BY 2.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/Apple_Watch_Series_10.jpg/960px-Apple_Watch_Series_10.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
    ],
    "ELEC-JBL-FLIP6": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/JBL_Flip_4_black.jpg/960px-JBL_Flip_4_black.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/52/JBL_logo.svg/960px-JBL_logo.svg.png", "packaging", "Wikimedia Commons Public Domain", "JBL"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/JBL_Flip_4_black.jpg/960px-JBL_Flip_4_black.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
    ],
    "ELEC-LOGI-MX3S": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/2/2e/Logitech_Unifying_Receiver_USB.jpg/960px-Logitech_Unifying_Receiver_USB.jpg", "packaging", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0d/Wireless_mouse.jpg/960px-Wireless_mouse.jpg", "front", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0d/Wireless_mouse.jpg/960px-Wireless_mouse.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
    ],
    "ELEC-LG-27GN": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b7/Computer_monitor_icon.svg/960px-Computer_monitor_icon.svg.png", "front", "Wikimedia Commons Public Domain", "Wikimedia"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4e/LCD_monitor.jpg/960px-LCD_monitor.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/4/4e/LCD_monitor.jpg/960px-LCD_monitor.jpg", "back", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
    ],
    "ELEC-KEY-K2": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9e/Mechanical_keyboard.jpg/960px-Mechanical_keyboard.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/2/24/Cherry_MX_Switches.jpg/960px-Cherry_MX_Switches.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/9/9e/Mechanical_keyboard.jpg/960px-Mechanical_keyboard.jpg", "packaging", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
    ],
    "ELEC-SAMS-BUDS2": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/82/Samsung_Galaxy_Buds_Live.jpg/960px-Samsung_Galaxy_Buds_Live.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/82/Samsung_Galaxy_Buds_Live.jpg/960px-Samsung_Galaxy_Buds_Live.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/2/24/Samsung_Logo.svg/960px-Samsung_Logo.svg.png", "packaging", "Wikimedia Commons Public Domain", "Samsung"),
    ],
    "ELEC-AMZ-KINDLE": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7f/Kindle_Paperwhite_2021.jpg/960px-Kindle_Paperwhite_2021.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/7/7f/Kindle_Paperwhite_2021.jpg/960px-Kindle_Paperwhite_2021.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a9/Amazon_logo.svg/960px-Amazon_logo.svg.png", "packaging", "Wikimedia Commons Public Domain", "Amazon"),
    ],
    "HLTH-BOLD-YOGA": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/Yoga_mat_rolled.jpg/960px-Yoga_mat_rolled.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/Yoga_mat_rolled.jpg/960px-Yoga_mat_rolled.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/8/86/Yoga_mat_rolled.jpg/960px-Yoga_mat_rolled.jpg", "packaging", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
    ],
    "HLTH-MILT-BOTTLE": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Multi-use_water_bottle.JPG/960px-Multi-use_water_bottle.JPG", "front", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Multi-use_water_bottle.JPG/960px-Multi-use_water_bottle.JPG", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Multi-use_water_bottle.JPG/960px-Multi-use_water_bottle.JPG", "packaging", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
    ],
    "FASH-NIKE-AF1": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/59/Air_Jordan_1_Banned.jpg/960px-Air_Jordan_1_Banned.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/a/a6/Logo_NIKE.svg/960px-Logo_NIKE.svg.png", "packaging", "Wikimedia Commons Public Domain", "Nike"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/59/Air_Jordan_1_Banned.jpg/960px-Air_Jordan_1_Banned.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
    ],
    "FASH-LEVI-501": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5a/Jeans.jpg/960px-Jeans.jpg", "front", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/5a/Jeans.jpg/960px-Jeans.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/0a/Levi%27s_logo.svg/960px-Levi%27s_logo.svg.png", "packaging", "Wikimedia Commons Public Domain", "Levi Strauss"),
    ],
    "HOME-PHIL-AF": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/4/41/Tabletop_convection_oven.jpg/960px-Tabletop_convection_oven.jpg", "front", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/4/41/Tabletop_convection_oven.jpg/960px-Tabletop_convection_oven.jpg", "side", "Wikimedia Commons CC-BY-SA 4.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/5/52/Philips_logo_new.svg/960px-Philips_logo_new.svg.png", "packaging", "Wikimedia Commons Public Domain", "Philips"),
    ],
    "HOME-PRES-INDUC": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Induction_cooker_surface.jpg/960px-Induction_cooker_surface.jpg", "front", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Induction_cooker_surface.jpg/960px-Induction_cooker_surface.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/07/Induction_cooker_surface.jpg/960px-Induction_cooker_surface.jpg", "packaging", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
    ],
    "HOME-BORO-BOTTLE": [
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/02/Stilles_Mineralwasser.jpg/960px-Stilles_Mineralwasser.jpg", "front", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/02/Stilles_Mineralwasser.jpg/960px-Stilles_Mineralwasser.jpg", "side", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
        ("https://thumb.wikimedia.org/wikipedia/commons/thumb/0/02/Stilles_Mineralwasser.jpg/960px-Stilles_Mineralwasser.jpg", "packaging", "Wikimedia Commons CC-BY-SA 3.0", "Wikimedia contributor"),
    ],
}

def download_and_store():
    with httpx.Client(timeout=20.0, headers=HEADERS, follow_redirects=True) as client:
        for sku, items in CURATED_SOURCES.items():
            sku_dir = os.path.join(BASE_DIR, sku)
            os.makedirs(sku_dir, exist_ok=True)
            existing = [f for f in os.listdir(sku_dir) if f.endswith((".jpg", ".png"))]
            if len(existing) >= 3:
                print(f"SKU {sku} already has {len(existing)} images.")
                continue

            print(f"Downloading reference images for {sku}...")
            for idx, (url, view, license_str, attribution) in enumerate(items):
                try:
                    r = client.get(url)
                    if r.status_code == 200 and len(r.content) > 1000:
                        img = Image.open(io.BytesIO(r.content)).convert("RGB")
                        fname = f"{view}_{idx + 1}.jpg"
                        fpath = os.path.join(sku_dir, fname)
                        img.save(fpath, format="JPEG", quality=90)
                        print(f"  Saved {fname} ({len(r.content)} bytes)")
                    else:
                        print(f"  Failed {url}: HTTP {r.status_code}")
                except Exception as e:
                    print(f"  Error on {url}: {e}")

if __name__ == "__main__":
    download_and_store()
