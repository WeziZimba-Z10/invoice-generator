# Invoice Generator

A web app for freelancers and small businesses to manage clients, send quotes, and create, track and send invoices. Built with Python and Django.

[![CI](https://github.com/WeziZimba-Z10/invoice-generator/actions/workflows/ci.yml/badge.svg)](https://github.com/WeziZimba-Z10/invoice-generator/actions/workflows/ci.yml)

**Live demo:** _coming soon_

## Screenshots

**Dashboard**

![Dashboard showing outstanding, overdue and paid totals](docs/screenshots/dashboard.png)

**Invoice list with status filters**

![Invoice list with filters and status badges](docs/screenshots/invoices.png)

**Invoice detail**

![Invoice detail with line items, tax and total](docs/screenshots/invoice-detail.png)

## Features

- User accounts: register, log in and log out
- Client management: add, edit, delete and list clients
- Invoices with multiple line items, tax rate and automatic totals
- Automatic invoice numbering per user (INV-0001, INV-0002, ...)
- Invoice statuses: draft, sent and paid, with an automatic **overdue** label for sent invoices past their due date
- Quotes with expiry dates that convert into draft invoices in one click
- PDF download and emailing (PDF attached) for invoices and quotes
- A currency per invoice and quote, with a default you choose in Settings
- Dashboard with outstanding, overdue and paid totals and recent invoices
- Invoice list filtering by status
- Every user can only see and change their own data
- Responsive layout that works on phones

## Tech stack

- **Backend:** Python 3.12, Django
- **Database:** SQLite (development), PostgreSQL (Docker and production)
- **PDFs:** ReportLab
- **Frontend:** Django templates and a hand-written CSS stylesheet
- **Tooling:** Docker, GitHub Actions
- **Version control:** Git and GitHub, with a branch and pull request per feature

## Getting started

You need Python 3.12 or newer and Git installed.

```bash
# 1. Clone the repository
git clone https://github.com/WeziZimba-Z10/invoice-generator.git
cd invoice-generator

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create the database tables
python manage.py migrate

# 5. Start the development server
python manage.py runserver
```

Then open http://127.0.0.1:8000 in your browser, create an account, add a client, and create your first invoice.

### Run the tests

```bash
python manage.py test
```

GitHub Actions runs them on every pull request, with both SQLite and PostgreSQL.

### Run with Docker

This runs the production setup with PostgreSQL:

```bash
docker compose up --build
```

## Configuration

Local development needs no configuration. Everything is set with environment variables:

| Variable | Purpose | Default |
| --- | --- | --- |
| `DJANGO_DEBUG` | Development mode. Must be `false` in production (the Docker image sets this) | `true` |
| `DJANGO_SECRET_KEY` | Required when debug is off | development key |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames | none |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Comma-separated origins, e.g. `https://example.com` | none |
| `DJANGO_HTTPS` | Redirect to HTTPS and use secure cookies | on when debug is off |
| `DATABASE_URL` | e.g. `postgres://user:password@host:5432/name` | local SQLite file |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | SMTP server | none, port `587`, TLS on |
| `DEFAULT_FROM_EMAIL` | Sender address, which your email provider must allow | `invoices@localhost` |

Without `EMAIL_HOST`, emails are printed to the terminal in development, and the Email link is hidden in production.

## Deployment

`render.yaml` describes the app and its database for [Render](https://render.com):

1. In Render, choose **New > Blueprint** and select this repository.
2. Approve the web service and database it lists. The secret key is generated for you.
3. To turn on emailing, add the email variables above to the web service.

For a public demo, leave emailing off: anyone can register, and any user can send email to any address through your mail account.

Check Render's current free plan limits first: free databases expire, and free services may block SMTP ports. Database migrations run each time the app starts.

## Project structure

```
invoice-generator/
├── accounts/     # registration, login, logout
├── clients/      # client model and pages
├── invoices/     # invoice and line item models, dashboard, pages
├── quotes/       # quotes and converting them to invoices
├── config/       # project settings and root URLs
├── templates/    # HTML templates
├── static/css/   # stylesheet
├── docs/         # README screenshots
├── Dockerfile, docker-compose.yml, render.yaml
└── manage.py
```

## Design decisions

- **Money is stored as `Decimal`, not `float`.** Floating-point numbers can't represent values like 0.1 exactly, which causes rounding errors in totals.
- **Totals are calculated, not stored.** Subtotal, tax and total are computed from the line items, so they can never get out of sync with the data.
- **"Overdue" is derived from the due date.** It isn't a stored status. A sent invoice whose due date has passed is overdue, so the label is always correct.
- **Data is scoped to the logged-in user.** Every query filters by owner, and other users' records return a 404 page.
- **Clients with invoices can't be deleted.** The relationship is protected so financial records are never lost by accident.
- **Invoice and line items are saved in one database transaction**, so a failure can't leave a half-saved invoice.

- **A quote converts only once.** The row is locked during conversion, so a double click can't create two invoices, and a converted quote can no longer be edited.
- **An emailed draft becomes "sent" only if the email goes out.** If the mail server fails, the invoice stays a draft.

## Roadmap

- [x] User accounts
- [x] Client management
- [x] Invoices with line items and totals
- [x] Dashboard, overdue invoices and filters
- [x] Styling and responsive layout
- [x] PDF export and emailing invoices
- [x] Quotes that convert into invoices
- [x] Automated tests and continuous integration (GitHub Actions)
- [x] Docker setup
- [ ] Deployment (configuration ready, not yet live)

## Author

Built by Wezi Zimba as a portfolio project while learning full-stack development.
