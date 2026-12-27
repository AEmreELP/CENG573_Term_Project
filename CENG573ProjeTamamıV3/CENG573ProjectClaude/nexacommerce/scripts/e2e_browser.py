# Browser end-to-end check used during development. Expects the stack on :8080, Playwright with Chromium at
# /tmp/chromium and an SMTP sink logging to /tmp/mail.log. Adjust these paths before running.
import os
import quopri
import tempfile
import re
import sys
import time

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:8080"
PASSWORD = os.environ.get("E2E_PASSWORD", "")  # set E2E_PASSWORD to the seeded demo password
TMP = os.environ.get("E2E_TMP", tempfile.gettempdir())
problems: list[str] = []
expect.set_options(timeout=10000)


def step(name):
    print("OK ", name, flush=True)


def watch(page, who):
    page.on("pageerror", lambda e: problems.append(f"{who} pageerror: {e}"))
    page.on("response", lambda r: r.status >= 400 and "/auth/refresh" not in r.url
            and problems.append(f"{who} HTTP {r.status} {r.request.method} {r.url}"))


def login(page, email, password=PASSWORD):
    page.goto(f"{BASE}/login")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(password)
    page.locator("main").get_by_role("button", name="Log in").click()
    expect(page.get_by_role("heading", name=re.compile("Hello"))).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get("E2E_CHROMIUM", os.path.join(TMP, "chromium")), args=["--no-sandbox", "--no-zygote"])
    shopper = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    watch(shopper, "customer")

    shopper.goto(BASE)
    expect(shopper.get_by_role("heading", name="Featured")).to_be_visible()
    expect(shopper.locator("main img").first).to_be_visible()
    shopper.wait_for_load_state("networkidle")
    assert shopper.locator("main img").first.evaluate("i => i.naturalWidth") > 0
    shopper.screenshot(path=os.path.join(TMP, "e2e", "home.png"))
    step("home page with seeded products and images")

    shopper.get_by_label("Search products").fill("Keyboard")
    shopper.get_by_role("button", name="Search", exact=True).click()
    shopper.get_by_role("link", name=re.compile("Mechanical Keyboard")).click()
    shopper.get_by_role("button", name="Add to cart").click()
    expect(shopper.get_by_role("link", name="Cart (1)")).to_be_visible()
    step("guest search and add to cart")

    email = f"e2e{int(time.time())}@nexacommerce.example"
    shopper.goto(f"{BASE}/register")
    for label, value in (("First name", "Erin"), ("Last name", "Tester"), ("Email address", email),
                         ("Password", PASSWORD), ("Confirm password", PASSWORD)):
        shopper.get_by_label(label, exact=True).fill(value)
    shopper.get_by_label("I accept the terms and conditions").check()
    shopper.locator("main").get_by_role("button", name="Register").click()
    expect(shopper.get_by_role("heading", name="Hello, Erin")).to_be_visible()
    expect(shopper.get_by_role("link", name="Cart (1)")).to_be_visible()
    step("registration keeps guest cart")

    link = None
    for _ in range(30):
        mail = quopri.decodestring(open(os.path.join(TMP, "mail.log"), "rb").read()).decode(errors="ignore")
        block = mail.split(f"To: {email}")
        found = [m for part in block[1:] for m in re.findall(r"/verify-email\?token=[\w-]+", part)]
        if found:
            link = found[0]
            break
        time.sleep(1)
    assert link, "no verification email arrived over SMTP"
    shopper.goto(BASE + link)
    shopper.get_by_role("button", name="Verify my email").click()
    expect(shopper.get_by_text("Your email is verified.")).to_be_visible()
    step("verification email delivered by worker over SMTP and accepted")

    shopper.goto(f"{BASE}/cart")
    shopper.get_by_label("Coupon code").fill("WELCOME10")
    shopper.get_by_role("button", name="Apply").click()
    expect(shopper.get_by_text("Coupon WELCOME10")).to_be_visible()
    shopper.get_by_role("link", name="Checkout").click()
    for kind in ("shipping", "billing"):
        shopper.get_by_text(f"Add a new {kind} address").click()
        form = shopper.locator("details", has_text=f"Add a new {kind} address")
        for label, value in (("Full name", "Erin Tester"), ("Address", "5 Demo Road"), ("City", "Town"),
                             ("Postal code", "12345"), ("Country code (e.g. US, TR)", "TR")):
            form.get_by_label(label, exact=True).fill(value)
        form.get_by_role("button", name="Save").click()
        expect(shopper.locator(f"input[name={kind}]")).to_be_checked()
    shopper.screenshot(path=os.path.join(TMP, "e2e", "checkout.png"), full_page=True)
    shopper.get_by_role("button", name="Place order and pay").click()
    shopper.get_by_role("button", name="Pay with mock provider").click()
    shopper.get_by_role("button", name="Simulate failure").click()
    expect(shopper.get_by_role("heading", name="Payment not completed")).to_be_visible()
    shopper.get_by_role("link", name="Try again").click()
    shopper.get_by_role("button", name="Pay with mock provider").click()
    shopper.get_by_role("button", name="Simulate success").click()
    expect(shopper.get_by_role("heading", name="Payment successful")).to_be_visible()
    shopper.get_by_role("link", name="View order").click()
    expect(shopper.get_by_role("heading", name=re.compile("^Order NX-"))).to_be_visible()
    reference = shopper.get_by_role("heading", name=re.compile("^Order NX-")).inner_text().split()[1]
    order_url = shopper.url
    with shopper.expect_download() as download:
        shopper.get_by_role("button", name="Download invoice").click()
    assert open(download.value.path(), "rb").read(4) == b"%PDF"
    step(f"checkout with coupon, failed then successful payment, invoice PDF ({reference})")

    shopper.reload()
    expect(shopper.get_by_role("heading", name=re.compile("^Order NX-"))).to_be_visible()
    step("session survives page reload via refresh cookie")

    staff = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    watch(staff, "admin")
    login(staff, "admin1@nexacommerce.example")
    staff.goto(f"{BASE}/admin")
    expect(staff.get_by_text("Total sales")).to_be_visible()
    staff.screenshot(path=os.path.join(TMP, "e2e", "admin.png"))
    for slug in ("products", "categories", "inventory", "customers", "orders", "payments", "refunds", "returns",
                 "coupons", "promotions", "reviews", "tickets", "reports", "logs"):
        staff.goto(f"{BASE}/admin/{slug}")
        staff.wait_for_load_state("networkidle")
        expect(staff.locator("main section h1").first).to_be_visible()
        if slug not in ("reports",):
            expect(staff.locator("main table").first).to_be_visible()
    step("all 14 admin pages load with data")

    staff.goto(f"{BASE}/admin/orders")
    staff.get_by_label("Reference or email").fill(reference)
    staff.get_by_role("link", name=reference).click()
    for status in ("processing", "shipped", "delivered"):
        staff.get_by_role("button", name=f"Mark {status}").click()
        expect(staff.get_by_role("button", name=f"Mark {status}")).to_have_count(0)
    step("admin fulfils order")

    shopper.goto(order_url)
    shopper.get_by_role("button", name="Request return / refund").click()
    shopper.get_by_label("Reason").fill("E2E wrong size " + reference)
    shopper.get_by_role("button", name="Submit request").click()
    expect(shopper.get_by_text("return requested").first).to_be_visible()
    staff.goto(f"{BASE}/admin/returns")
    staff.on("dialog", lambda d: d.accept("Inspected, unused"))
    row = staff.locator("tr", has_text="E2E wrong size " + reference)
    for action in ("approve", "receive", "refund"):
        row.get_by_role("button", name=action, exact=True).click()
        expect(row.get_by_role("button", name=action, exact=True)).to_have_count(0)
    shopper.goto(order_url)
    expect(shopper.get_by_text("partially refunded").first).to_be_visible()
    step("return: request, approve, receive, refund")

    staff.goto(f"{BASE}/admin/products")
    staff.get_by_role("button", name="New").click()
    dialog = staff.get_by_role("dialog")
    dialog.get_by_label("SKU", exact=True).fill(f"E2E-{int(time.time())}")
    dialog.get_by_label("Name", exact=True).fill("Browser Made Lamp")
    dialog.get_by_label("Regular price").fill("19.90")
    dialog.get_by_label("Status").select_option("active")
    dialog.get_by_label("Initial stock", exact=True).fill("4")
    dialog.get_by_role("button", name="Save").click()
    expect(staff.get_by_role("cell", name="Browser Made Lamp")).to_be_visible()
    staff.locator("tr", has_text="Browser Made Lamp").get_by_role("button", name="Edit").click()
    staff.get_by_role("dialog").get_by_label("Regular price").fill("21.00")
    staff.get_by_role("dialog").get_by_role("button", name="Save").click()
    expect(staff.locator("tr", has_text="Browser Made Lamp")).to_contain_text("$21.00")
    step("admin creates and edits a product")

    shopper.goto(f"{BASE}/account/support")
    shopper.get_by_label("Subject").fill("Where is my refund")
    shopper.get_by_label("Message").fill("Please check.")
    shopper.get_by_role("button", name="Open ticket").click()
    expect(shopper.get_by_role("link", name=re.compile("Where is my refund"))).to_be_visible()
    for slug in ("", "/profile", "/security", "/sessions", "/addresses", "/orders", "/invoices", "/wishlist",
                 "/reviews", "/returns", "/refunds", "/notifications"):
        shopper.goto(f"{BASE}/account{slug}")
        expect(shopper.locator("main section h1, main section h2").first).to_be_visible()
        shopper.wait_for_load_state("networkidle")
    step("support ticket and all account pages")

    root = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    watch(root, "superadmin")
    login(root, "superadmin@nexacommerce.example")
    for slug in ("", "/admins", "/roles", "/users", "/settings", "/integrations", "/sessions", "/audit"):
        root.goto(f"{BASE}/superadmin{slug}")
        expect(root.locator("main section h1").first).to_be_visible()
        root.wait_for_load_state("networkidle")
    root.goto(f"{BASE}/superadmin/settings")
    card = root.locator(".card", has=root.get_by_role("heading", name="Tax"))
    card.get_by_label("Default tax rate").fill("0.18")
    card.get_by_role("button", name="Save").click()
    expect(root.get_by_text("Settings saved.")).to_be_visible()
    card.get_by_label("Default tax rate").fill("0.20")
    card.get_by_role("button", name="Save").click()
    root.goto(f"{BASE}/superadmin/integrations")
    root.locator(".card", has_text="Email configuration").get_by_role("button", name="Check connection").click()
    expect(root.get_by_text("Status: ok")).to_be_visible()
    step("all super admin pages, settings change, SMTP check")

    phone = browser.new_context(viewport={"width": 390, "height": 844}).new_page()
    watch(phone, "mobile")
    for path in ("/", "/products", "/cart", "/privacy", "/terms", "/contact", "/does-not-exist"):
        phone.goto(BASE + path)
        phone.wait_for_load_state("networkidle")
        overflow = phone.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 1:
            problems.append(f"mobile overflow {overflow}px on {path}")
    phone.goto(f"{BASE}/products")
    phone.wait_for_load_state("networkidle")
    phone.screenshot(path=os.path.join(TMP, "e2e", "mobile.png"))
    step("mobile layout")
    browser.close()

print("PROBLEMS:")
print("\n".join(problems) or "none")
sys.exit(0)
