import os
import subprocess
import sys
import time

import httpx
from playwright.sync_api import expect, sync_playwright


def test_towing_cards_hidden_until_a_towing_fill_exists(tmp_path):
    env = {**os.environ, "GARAGE_DATA_DIR": str(tmp_path), "GARAGE_NOTIFY_WORKER": "false"}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8767"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = "http://127.0.0.1:8767"
    try:
        for _ in range(70):
            try:
                if httpx.get(url + "/api/status").status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        with httpx.Client(base_url=url) as c:
            c.post("/api/setup", json={"username": "demo-driver", "password": "demo-password"})
            c.put("/api/vehicles/1", json={"name": "Demo Truck", "year": "2024", "mileage": 10000, "icon": "🚗"})
            for day, miles, gallons in ((1, 10000, 15), (3, 10300, 10), (5, 10600, 10)):
                c.post("/api/fuel", json={"vehicle_id": 1, "date": f"2026-09-{day:02}", "odometer": miles, "gallons": gallons, "cost": gallons * 3.5})
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for width, height in ((1280, 960), (280, 800)):
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(url)
                page.locator("[name=username]").fill("demo-driver")
                page.locator("[name=password]").fill("demo-password")
                page.get_by_role("button", name="Sign in", exact=True).click()
                page.locator(".vehicle-card").first.click()
                page.get_by_role("button", name="Fuel", exact=True).click()
                expect(page.locator(".fuel-stat")).to_have_count(2)
                expect(page.locator(".fuel-stat").nth(0)).to_contain_text("30.0 mpg")
                expect(page.locator(".fuel-stat").nth(1)).to_contain_text("$0.117")
                expect(page.locator(".fuel-stats")).not_to_contain_text("Towing average")
                expect(page.locator(".fuel-overall")).to_have_count(0)
                if os.environ.get("SHOTS"):
                    page.screenshot(path=f"/tmp/shot-notow-{width}.png", full_page=False)
                page.get_by_role("button", name="+ Log fill-up", exact=True).click()
                page.locator("#fuelForm [name=date]").fill("2026-09-07")
                page.locator("#fuelForm [name=odometer]").fill("10900")
                page.locator("#fuelForm [name=gallons]").fill("10")
                page.locator("#fuelForm [name=cost]").fill("35")
                page.locator("#fuelForm [name=towing]").check()
                page.locator("#fuelForm").get_by_role("button", name="Save", exact=True).click()
                expect(page.locator(".fuel-stat")).to_have_count(4)
                expect(page.locator(".fuel-stats")).to_contain_text("Towing average")
                if os.environ.get("SHOTS"):
                    page.screenshot(path=f"/tmp/shot-tow-{width}.png", full_page=False)
                page.close()
                with httpx.Client(base_url=url) as c:
                    c.post("/api/login", json={"username": "demo-driver", "password": "demo-password"})
                    for row in c.get("/api/fuel").json():
                        if row["date"] == "2026-09-07":
                            c.delete(f"/api/fuel/{row['id']}")
    finally:
        proc.terminate()
