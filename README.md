# Atlas Walk

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-vanilla-F7DF1E?logo=javascript&logoColor=black)
![Stripe](https://img.shields.io/badge/Stripe-test%20mode-635BFF?logo=stripe&logoColor=white)

**A trilingual online store for men's running and walking clothes, inspired by the Atlas mountains.**

Atlas Walk covers the full shopping journey: browsing, filtering, cart, checkout, order history and reviews,
plus an admin area for running the store. It is available in English, French and Arabic (with a right-to-left
layout), and prices are in Moroccan dirhams (MAD).

It is built with Django and plain JavaScript, with no front-end framework and no build step.

> This is a portfolio project. Payments run in test mode only, and no real orders are fulfilled.

## Contents

- [Features](#features)
- [Tech stack](#tech-stack)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [Test payments](#test-payments)
- [Project structure](#project-structure)
- [Technical highlights](#technical-highlights)
- [Translations](#translations)
- [Tests](#tests)
- [Current limits](#current-limits)
- [Credits](#credits)

## Features

### Shopping

- **Catalog:** categories, photo galleries, and stock tracked for each size and color combination.
- **Search and filters:** filter by category, price range, size and color, sort the results, and search in all
  three languages at once.
- **Cart:** works without an account, updates without page reloads, and shows progress toward free delivery.
- **Checkout:** Stripe Checkout in test mode, or a built-in test payment page that needs no Stripe account.

### Customer accounts

- **Sign-in:** email login, password change, and password reset by email.
- **Orders:** order history and details. Each order keeps the prices paid at the time of purchase.
- **Favorites:** save products from any product card or page.
- **Reviews:** one star rating and review per customer and product, with a "Verified buyer" badge.

### Store management

- **Admin panel:** manage products, variants, translations, orders and reviews, in a theme matching the store.
- **Sales dashboard:** orders and revenue for today, this month and all time, with daily and monthly breakdowns.

### Interface

- **Three languages:** interface texts and product content in English, French and Arabic.
- **Themes:** automatic (follows the device), light and dark.
- **Responsive design:** adapts to desktop and phone screens.

## Tech stack

| Area | Technology |
|---|---|
| Back end | Python 3.12, Django 5.2 |
| Front end | Django templates, vanilla JavaScript, custom CSS |
| Database | SQLite (development) |
| Payments | Stripe Checkout (test mode) |
| Translations | Django i18n, Babel, django-modeltranslation |
| Images | Pillow |

## Getting started

You need **Python 3.12** and **Git**. The commands below are for Windows PowerShell. On macOS or Linux, use
`python3` to create the environment and `source .venv/bin/activate` to activate it.

**1. Get the code and install the dependencies**

```powershell
git clone https://github.com/VICTORxEVO/atlas-walk.git
cd atlas-walk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**2. Create the database and load the sample store**

```powershell
python manage.py migrate
python manage.py seed_products        # categories, sizes, colors, products and their translations
python manage.py load_sample_photos   # sample product photos from Unsplash
python manage.py seed_reviews         # demo reviews and ratings
python manage.py createsuperuser      # your admin account
```

**3. Start the server**

```powershell
python manage.py runserver
```

| Page | Address |
|---|---|
| Store | http://127.0.0.1:8000/ |
| Admin | http://127.0.0.1:8000/en/admin/ |

## Configuration

No configuration is needed to run the store locally. To change the defaults, copy `.env.example` to `.env` and
set the values you need. `.env` is ignored by Git.

| Variable | Purpose | Default |
|---|---|---|
| `STRIPE_SECRET_KEY` | Stripe **test** key (`sk_test_…`) | Empty: uses the local test payment page |
| `STRIPE_WEBHOOK_SECRET` | Verifies Stripe webhook messages (`whsec_…`) | Empty: webhook messages are rejected |
| `DJANGO_SECRET_KEY` | Django's signing key | Development-only value |
| `DJANGO_DEBUG` | Debug mode, `True` or `False` | `True` |
| `DJANGO_EMAIL_BACKEND` | How emails are sent | Printed in the terminal |

## Test payments

Both payment pages accept the test card **`4242 4242 4242 4242`**, any future date and any 3-digit CVC.

- **Without a Stripe key:** the store uses its own test payment page. It is available only in debug mode.
- **With a Stripe test key:** customers pay on Stripe's hosted test page. Live keys are not accepted.

To test the webhook locally, run the [Stripe CLI](https://docs.stripe.com/stripe-cli) and put the `whsec_…`
secret it prints in `.env`:

```powershell
stripe listen --forward-to localhost:8000/stripe/webhook/
```

## Project structure

```text
atlas-walk/
├── accounts/     Sign-up, email login, password change and reset
├── cart/         Session-based shopping cart
├── catalog/      Products, variants, search, filters, sample data
├── favorites/    Saved products
├── orders/       Checkout, payments, order history, sales dashboard
├── reviews/      Ratings and customer reviews
├── config/       Django settings and root URLs
├── locale/       French and Arabic interface translations
├── static/       CSS, JavaScript and logo
└── templates/    Shared layout, partials and admin theme
```

## Technical highlights

- **Payments are verified on the server.** The success page asks Stripe whether the session is paid, and webhook
  signatures are checked. Stripe card details are entered on Stripe's page and never reach this server.
- **Marking an order as paid is safe to repeat.** The success page and the webhook can both report the same
  payment: it runs in a transaction, and stock is reduced only once.
- **Prices always come from the database.** The cart stores only variant IDs and quantities, and money uses
  `Decimal` values.
- **Order history is stable.** Order lines copy the product name, size, color and price, so later catalog changes
  don't affect past orders.
- **Customer data is private.** Customers can open only their own orders, and login takes similar time for
  unknown emails and wrong passwords.
- **Product lists avoid N+1 queries** by loading photos and variants together.
- **JavaScript is an enhancement.** Filters and add-to-cart are regular HTML forms that JavaScript improves.

## Translations

**Interface texts** are kept in `locale/translations_data.py`. After changing a text, run:

```powershell
python manage.py translations extract   # find new or changed texts
python locale/fill_translations.py      # copy the translations into the .po files
python manage.py translations compile   # build the .mo files Django reads
```

These custom commands use Babel instead of GNU gettext, which makes them easy to run on Windows.

**Product content** is translated in the admin, with one field per language. Missing French or Arabic text falls
back to English. To fill in the sample products' translations without overwriting your edits, run:

```powershell
python manage.py translate_catalog
```

## Tests

The test suite has 123 tests covering the catalog, cart, accounts, favorites, reviews, orders, payments and
translations.

```powershell
python manage.py test
```

## Current limits

The project is set up for local development. A public deployment would need a production database, hosting for
static and uploaded files, an email service, and production settings such as `DJANGO_SECRET_KEY`,
`DJANGO_DEBUG=False` and `ALLOWED_HOSTS`.

## Credits

Product photos are from [Unsplash](https://unsplash.com/license).
