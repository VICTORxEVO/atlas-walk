# Atlas Walk

An online store for men's outdoor clothing, focused on running and walking. Built with **Django (Python)** and **JavaScript**.

## Features (planned)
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

## Credits
Photos from [Unsplash](https://unsplash.com/license) (free license).
