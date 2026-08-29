# Haggle

Automated bargaining / negotiation backend system.

## Project Structure

```text
haggle/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── db/
│   │   │   └── database.py
│   │   ├── models/
│   │   │   ├── merchant.py
│   │   │   ├── product.py
│   │   │   ├── inventory.py
│   │   │   └── policy.py
│   │   ├── schemas/
│   │   │   ├── merchant.py
│   │   │   ├── product.py
│   │   │   └── policy.py
│   │   └── api/
│   │       ├── merchants.py
│   │       ├── products.py
│   │       └── policies.py
│   ├── requirements.txt
│   └── .env
├── docker-compose.yml
└── README.md
```

## Getting Started

1. Navigate to `backend/`
2. Create and activate a virtual environment
3. Install dependencies: `pip install -r requirements.txt`
4. Run application: `uvicorn app.main:app --reload`
