# Atlas Walk

An online store for men's outdoor clothing, focused on running and walking. Built with **Django (Python)** and **JavaScript**.

## Features
- Product catalog with photos, sizes (S–XL), colors and prices in MAD
- Search and filters (category, price, size)
- Shopping cart
- User accounts (sign up / login)
- Checkout with Stripe (test mode)
- Order history
- Admin panel to manage products
- Reviews & ratings
- Favorites
- Three languages: English, French, Arabic (right-to-left layout)

## Run locally (Windows / PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_products        # sample categories, sizes, colors, products
python manage.py load_sample_photos   # free Unsplash photos for the samples
python manage.py seed_reviews         # demo customer reviews and star ratings
python manage.py createsuperuser      # your admin account
python manage.py runserver
```
Then open http://127.0.0.1:8000/ (store) and http://127.0.0.1:8000/en/admin/ (admin).

## Test payments (Stripe)
1. Create a free Stripe account and stay in **test mode**.
2. Copy `.env.example` to `.env` and paste your **test** secret key (`sk_test_…`). Live keys are refused.
3. Restart the server. At checkout, pay with the test card `4242 4242 4242 4242`, any future date, any CVC.

Optional: to test the webhook locally, run `stripe listen --forward-to localhost:8000/stripe/webhook/`
with the [Stripe CLI](https://docs.stripe.com/stripe-cli) and put the `whsec_…` secret it prints in `.env`.

## Credits
Photos from [Unsplash](https://unsplash.com/license) (free license).
