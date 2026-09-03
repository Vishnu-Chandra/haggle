# 🛍️ Haggle — Agentic AI Commerce Platform

> **Where buyers negotiate, merchants optimize, and AI connects the two.**

Haggle is an **AI-powered agentic commerce platform** that transforms traditional e-commerce from a fixed-price shopping experience into an intelligent, interactive commerce ecosystem.

Instead of simply accepting a listed price, customers can interact with a **Buyer Agent** that communicates with a **Merchant Agent** to negotiate a mutually acceptable deal.

Once a deal is reached, Haggle securely handles checkout, payment verification, inventory updates, and order completion.

The platform then closes the loop by analyzing commerce activity and generating **AI-assisted merchant optimization recommendations**, such as bundle opportunities, restocking recommendations, margin optimization, and negotiation optimization.

---

### 🌐 Live Demo

**Frontend:** https://haggle-sepia.vercel.app/

---


## 🚀 Why Haggle?

Traditional e-commerce generally follows:

```text
Customer
   ↓
Browse Product
   ↓
Fixed Price
   ↓
Add to Cart
   ↓
Checkout
```

Haggle introduces an **agentic interaction layer**:

```text
                         HAGGLE
                           │
              ┌────────────┴────────────┐
              │                         │
        BUYER AGENT              MERCHANT AGENT
              │                         │
              └─────── NEGOTIATE ──────┘
                           │
                           ▼
                    ACCEPTED DEAL
                           │
                           ▼
                          CART
                           │
                           ▼
                        CHECKOUT
                           │
                           ▼
                        PAYMENT
                           │
                           ▼
                    COMMERCE DATA
                           │
                           ▼
                    AI OPTIMIZATION
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
           Bundles      Restocking    Margins
           & Deals      Suggestions   & Pricing
```

Haggle combines:

- 🤖 Agentic Buyer–Merchant interaction
- 💬 Natural-language negotiation
- 💰 Deterministic pricing
- 🛒 Secure checkout
- 📦 Inventory management
- 🎁 Intelligent bundles
- 🏪 Multi-merchant commerce
- 📊 Merchant analytics
- 🧠 AI-powered growth recommendations
- 🎯 Personalized customer intelligence
- 🔐 Authentication and authorization

---

# 🤖 1. Agentic Buyer–Merchant Negotiation

The core feature of Haggle is **agentic commerce negotiation**.

Instead of a customer simply asking a chatbot for a discount, Haggle models the interaction as communication between two AI agents representing the two sides of a commerce transaction.

```text
Customer / User
       │
       ▼
  Buyer Agent
       │
       │ Negotiation Request
       ▼
 Merchant Agent
       │
       │ Evaluate Merchant Constraints
       ▼
Deterministic Commerce Engine
       │
       ├── Price
       ├── Quantity
       ├── Inventory
       ├── Margin
       └── Merchant Policy
       │
       ▼
Accept / Counter / Reject
       │
       ▼
  Buyer Agent
       │
       ▼
Customer / User
```

For example, a customer can say:

> "Can you give me a better price if I buy 2?"

The Buyer Agent understands the customer's intent and extracts relevant information such as:

- Product
- Quantity
- Requested price or discount
- Negotiation intent
- Conversation context

The Merchant Agent represents merchant-side business constraints such as:

- Listed price
- Cost price
- Minimum acceptable price
- Margin requirements
- Inventory availability
- Negotiation policies
- Maximum order limits

The negotiation can result in:

```text
ACCEPT
   or
COUNTER
   or
REJECT
```

The negotiation is multi-turn and maintains state throughout the conversation.

---

# 🧠 2. AI + Deterministic Commerce Architecture

A core design principle of Haggle is:

> **AI assists with intelligence and communication, while deterministic backend services control business-critical decisions.**

The architecture is:

```text
Natural Language
      ↓
LLM / AI
      ↓
Intent + Entities
      ↓
Buyer Agent
      ↓
Merchant Agent
      ↓
Deterministic Commerce Engine
      ↓
Pricing / Margin / Inventory Rules
      ↓
ACCEPT / COUNTER / REJECT
```

The LLM does **not** invent the final transaction price.

Instead:

### AI handles

- Intent understanding
- Entity extraction
- Natural-language interaction
- Agent communication
- Explanation generation
- Recommendation explanations
- Conversational responses

### Backend handles

- Product prices
- Discounts
- Negotiated totals
- Inventory
- Order totals
- Payment amounts
- Bundle prices
- Revenue
- Profit
- Recommendation scores
- Merchant action execution

This creates a controlled boundary between generative AI and authoritative commerce logic.

### Key principle

> **The AI understands and communicates. The backend decides and executes.**

This separation makes the system more reliable for commerce operations where incorrect prices, inventory values, payment amounts, or order states can have direct business consequences.

---

# 💬 3. Multi-Turn Negotiation

Negotiations maintain state across multiple messages.

Example:

```text
Customer:
"I want 2 shirts."

Buyer Agent:
"Sure. What price would you like?"

Customer:
"Can you do ₹900?"

Merchant Agent:
"I can offer them for ₹1,000."

Customer:
"₹950?"

Merchant Agent:
"Deal."
```

The system maintains:

- Negotiation state
- Product
- Quantity
- Current offer
- Counter-offer
- Accepted offer
- Negotiation status

Negotiations can also be cancelled safely.

Haggle includes stale-offer protection so that previously invalid offers cannot accidentally become accepted transactions.

---

# 📦 4. Quantity-Aware Negotiation

Haggle understands quantities expressed in both numeric and natural-language forms.

Examples:

```text
"2 shirts"
"two shirts"
"I need three"
"Can I get 5?"
```

Quantity affects:

- Inventory validation
- Original total
- Cost total
- Discount
- Minimum acceptable price
- Maximum order value
- Final negotiated price

The backend validates quantity before accepting an offer.

This ensures that a negotiated deal is always evaluated against the actual requested quantity and available inventory.

---

# 🧩 5. Semantic Product Resolution

Haggle can resolve natural-language product references.

For example:

```text
"shirt"
"shirts"
"t-shirt"
"t shirt"
"tee"
```

can be normalized and resolved to the appropriate product.

The product resolver combines:

- Deterministic normalization
- Alias handling
- Singular/plural normalization
- Character n-gram similarity
- Token similarity
- Ambiguity detection

The resolver also enforces:

- Merchant isolation
- Cross-merchant validation
- Product availability
- Ambiguity handling

No external vector database is required for this resolution layer.

---

# 👤 6. Customer Experience

The `USER` represents the customer/buyer side of Haggle.

Users can:

- Browse products
- View product details
- Search/select products
- Interact with the Buyer Agent
- Negotiate prices
- Negotiate quantities
- Accept counter-offers
- Add standard products to cart
- Add negotiated products to cart
- Purchase bundles
- Complete checkout
- Make payments
- View savings
- Receive personalized recommendations

Haggle follows a hybrid access model.

### Guests can

- Browse the storefront
- Browse products
- View public product information

### Authentication is required for

- Negotiation
- Checkout
- Orders
- Personal savings
- Customer-specific features

This keeps the storefront accessible while protecting personalized and transactional functionality.

---

# 🔐 7. Authentication & Authorization

Haggle uses JWT-based authentication with **two user types**:

```text
USER
ADMIN
```

These are authentication roles.

The **Buyer Agent** and **Merchant Agent** are AI agents operating within the commerce workflow. They are not separate application user accounts.

```text
                    HAGGLE USERS
                        │
             ┌──────────┴──────────┐
             │                     │
          ADMIN                  USER
             │                     │
     Merchant/Admin          Customer/Buyer
     capabilities             capabilities
```

---

## 👤 USER

The `USER` account represents the customer/buyer.

A user can:

- Browse products
- View product details
- Interact with the Buyer Agent
- Negotiate product prices
- Negotiate quantities
- Accept counter-offers
- Add products to cart
- Checkout
- Make payments
- View personal savings
- Receive personalized recommendations
- View orders

---

## 🛡️ ADMIN

The `ADMIN` account represents the platform/merchant administration side.

An admin can:

- Manage merchant-side functionality
- View commerce analytics
- Monitor negotiations
- View inventory analytics
- Review AI-generated growth recommendations
- Review bundle opportunities
- Approve merchant actions
- Manage products
- Manage business operations according to authorization rules

---

## Authentication Flow

```text
User
 │
 ▼
Login / Register
 │
 ▼
FastAPI Authentication API
 │
 ▼
JWT Token
 │
 ▼
Authenticated Session
 │
 ├──────────────► USER
 │
 └──────────────► ADMIN
```

Authentication endpoints include:

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
GET  /api/v1/auth/me
```

Registration creates a normal `USER` account.

Privileged `ADMIN` access is controlled by the backend and cannot be obtained simply by selecting an admin role during public registration.

---

## Authorization

Authorization is enforced on the backend.

The frontend may hide or redirect users from pages they should not access, but frontend restrictions are not considered a security boundary.

The backend verifies the authenticated user's role and ownership before allowing protected operations.

```text
USER
 │
 ├── Browse
 ├── Negotiate
 ├── Cart
 ├── Checkout
 ├── Orders
 ├── Savings
 └── Recommendations

ADMIN
 │
 ├── Merchant Dashboard
 ├── Analytics
 ├── Inventory
 ├── Negotiation Analytics
 ├── Growth Actions
 ├── Bundle Opportunities
 └── Administrative Operations
```

This keeps the authentication model simple while still providing role-based access to the appropriate functionality.

---

# 🛡️ 8. Multi-Tenant Security

Haggle supports multiple merchants under a commerce.

```text
Commerce
   │
   ├── Merchant A
   ├── Merchant B
   ├── Merchant C
   └── Merchant D
```

The backend enforces isolation based on:

- User identity
- User role
- Commerce ownership
- Merchant ownership
- Customer ownership
- Resource ownership

For example:

```text
User A
  │
  └── tries to access User B's order
                       │
                       ▼
                     DENIED
```

Similarly:

```text
Admin / Merchant Context A
       │
       └── tries to modify Merchant B's resource
                              │
                              ▼
                            DENIED
```

unless the authenticated user's authorized commerce relationship permits the operation.

---

# 🛒 9. Cart & Checkout

Haggle supports both standard and negotiated products.

### Standard product flow

```text
Product
   ↓
Listed Price
   ↓
Cart
   ↓
Checkout
```

### Negotiated product flow

```text
Buyer Agent
     ↓
Merchant Agent
     ↓
Negotiation
     ↓
Accepted Offer
     ↓
Negotiated Cart Item
     ↓
Checkout
```

Negotiated cart items retain information such as:

- Original price
- Negotiated price
- Quantity
- Negotiation ID
- Merchant
- Allocated amount

The frontend cannot override authoritative financial values.

The backend retrieves the accepted negotiation and determines the final transaction amount.

---

# 💳 10. Secure Payment Flow

Haggle integrates with **Razorpay** for payment processing.

The payment lifecycle is:

```text
Accepted Negotiation
        ↓
Create Order
        ↓
Calculate Authoritative Amount
        ↓
Create Razorpay Order
        ↓
Customer Payment
        ↓
Payment Verification
        ↓
Complete Order
        ↓
Update Inventory
```

The backend validates:

- Payment signature
- Expected amount
- Currency
- Order state
- Payment state

Payment verification uses cryptographic signature verification.

Production payment behavior is configured separately from local/mock development behavior.

---

# 🔒 11. Transaction Integrity & Concurrency

Haggle uses database transactions and row-level locking for inventory-sensitive operations.

The checkout flow follows:

```text
Database Transaction
        ↓
Lock Inventory Row
        ↓
Validate Stock
        ↓
Reserve Stock
        ↓
Create Order
        ↓
Commit
```

This protects against concurrent purchases of the same limited inventory.

Example:

```text
Stock = 1

User A ──► Checkout ──► SUCCESS
User B ──► Checkout ──► CONFLICT
```

Only one transaction can successfully reserve the final unit.

---

# 🎁 12. Intelligent Bundles

Haggle supports intelligent product bundles.

Bundle opportunities are detected using deterministic commerce data.

The system can consider:

- Product relationships
- Sales behavior
- Inventory
- Pricing
- Merchant relationships
- Bundle opportunity scores

Bundle pricing is calculated by deterministic backend business logic.

AI can explain why a bundle is attractive, but it does not invent the authoritative bundle price.

---

# 🏪 13. Multi-Merchant Commerce

Haggle supports a commerce structure where one commerce can manage multiple merchants.

```text
                     Commerce
                        │
             ┌──────────┼──────────┐
             │          │          │
        Merchant A  Merchant B  Merchant C
```

An admin can manage merchant-side functionality according to authorization rules.

Cross-merchant bundles are supported when participating merchants belong to the same commerce.

This allows multiple sellers to participate in a unified commerce experience while maintaining merchant-level ownership and authorization.

---

# 💰 14. Cross-Merchant Bundle Revenue Allocation

When a bundle contains products from multiple merchants, Haggle calculates each merchant's share deterministically.

Example:

```text
Product A = ₹600
Product B = ₹400

Bundle Total = ₹1,000
```

Allocation:

```text
Merchant A → ₹600
Merchant B → ₹400

Commerce Revenue → ₹1,000
```

The commerce revenue is counted once, preventing double counting.

The final allocation absorbs rounding residuals deterministically so the merchant allocations always reconcile with the actual bundle total.

---

# 📊 15. Merchant Analytics

Haggle provides the administrative side with detailed business analytics.

### Sales Analytics

- Revenue
- Orders
- Average Order Value
- Completed transactions

### Profitability Analytics

- Product cost
- Revenue
- Estimated profit
- Product profitability

### Negotiation Analytics

- Negotiation funnel
- Acceptance rate
- Counter-offers
- Negotiated revenue
- Negotiated profit
- Discount/concession behavior

### Inventory Analytics

- Stock levels
- Inventory performance
- Availability
- Restocking opportunities

All authoritative financial analytics are calculated deterministically.

---

# 🧠 16. AI Merchant Growth & Optimization

Haggle closes the commerce loop with an **AI-assisted merchant optimization layer**.

The system can identify opportunities such as:

### 🎁 Bundle Recommendation

Identify products that may perform well together.

### 📈 Margin Optimization

Identify opportunities to improve pricing or margins.

### 📦 Restock Recommendation

Identify products that may require inventory replenishment.

### 🤝 Negotiation Optimization

Identify opportunities to improve negotiation policies or pricing strategies.

### 🚀 Product Growth Recommendation

Identify products with potential for additional merchant action.

---

# 🔄 17. Merchant Optimization Flow

The optimization architecture is:

```text
Orders
  +
Inventory
  +
Negotiations
  +
Product Performance
        │
        ▼
Deterministic Analytics
        │
        ▼
Opportunity Detection
        │
        ▼
Recommendation
        │
        ▼
AI Explanation
        │
        ▼
Admin / Merchant Review
        │
        ▼
Admin / Merchant Approval
        │
        ▼
Deterministic Execution
```

The AI does not directly modify merchant business settings.

Instead:

```text
AI recommends
      ↓
Admin reviews
      ↓
Admin approves
      ↓
Backend executes
```

This creates a **human-in-the-loop AI system**.

---

# 🧠 18. AI Token Efficiency

Haggle is designed to avoid unnecessary LLM usage.

The system uses several optimization strategies.

## Deterministic Early Exits

If there is no meaningful information requiring AI interpretation:

```text
No meaningful data
        ↓
Skip LLM
        ↓
Return deterministic explanation
```

This prevents unnecessary API calls.

## Output Token Limits

AI explanation requests use conservative output-token limits to prevent unnecessarily long responses.

## Response Caching

Repeated identical insight requests can use a TTL-based cache.

Conceptually:

```text
Insight Request
      ↓
Canonical Deterministic Payload
      ↓
     Hash
      ↓
  Cache Lookup
    ↙       ↘
  HIT       MISS
   ↓          ↓
Return     LLM Call
             ↓
           Cache
```

Cache keys are based on the relevant deterministic input and insight/version context.

AI caching is never used as the authoritative source for:

- Prices
- Payments
- Inventory
- Orders
- Authorization
- Negotiated offers

---

# 🎯 19. Personalized Customer Intelligence

Haggle provides customer-specific recommendations.

Recommendation types include:

- Product Recommendation
- Bundle Recommendation
- Frequently Bought Together
- Haggle Opportunity
- Better Deal
- Similar Product

The recommendation engine uses deterministic scoring.

AI can generate natural-language explanations for recommendations.

Example:

```text
"You may like this product."

"This bundle could save you ₹X."

"Customers who bought this product also purchased..."
```

Customer-specific information is isolated to prevent data leakage between customers.

---

# 💡 20. Customer Savings

Customers can discover opportunities related to:

- Negotiated savings
- Bundle discounts
- Better deals
- Personalized offers

Savings are derived from authoritative commerce data rather than invented by the LLM.

---

# 🤖 21. Agent Architecture

Haggle's agentic architecture separates the customer-facing Buyer Agent from the merchant-facing Merchant Agent.

```text
                 CUSTOMER / USER
                        │
                        ▼
                 ┌─────────────┐
                 │ BUYER AGENT │
                 └──────┬──────┘
                        │
                        │ Negotiation
                        │ Request
                        ▼
              ┌──────────────────┐
              │ MERCHANT AGENT   │
              └────────┬─────────┘
                       │
                       ▼
             ┌──────────────────────┐
             │ DETERMINISTIC ENGINE │
             └──────────┬───────────┘
                        │
              ┌─────────┼─────────┐
              ▼         ▼         ▼
            Price    Inventory   Margin
              │         │         │
              └─────────┼─────────┘
                        │
                        ▼
                ACCEPT / COUNTER
                        │
                        ▼
                 ACCEPTED DEAL
                        │
                        ▼
                    CHECKOUT
                        │
                        ▼
                   TRANSACTION
                        │
                        ▼
                COMMERCE DATA
                        │
                        ▼
                 AI OPTIMIZATION
                        │
                        ▼
                     ADMIN
```

The important distinction is:

```text
USER / ADMIN
     ↓
Application Authentication

BUYER AGENT / MERCHANT AGENT
     ↓
AI Commerce Workflow
```

The agents are part of the application's intelligence layer and are not authentication roles.

---

# 🧠 22. LLM Architecture

Haggle uses LLMs as an intelligence and communication layer rather than as the system of record.

```text
                    LLM
                     │
          ┌──────────┼──────────┐
          ▼          ▼          ▼
       Intent    Explanation  Language
          │          │          │
          └──────────┼──────────┘
                     ▼
              Agentic Layer
                     │
          ┌──────────┴──────────┐
          ▼                     ▼
     Buyer Agent          Merchant Agent
          │                     │
          └──────────┬──────────┘
                     ▼
              Deterministic Backend
                     │
          ┌──────────┼──────────┐
          ▼          ▼          ▼
        Price    Inventory     Orders
          │          │          │
          └──────────┼──────────┘
                     ▼
                  PostgreSQL
```

This architecture provides a safety boundary around generative AI.

---

# 🏗️ 23. High-Level System Architecture

```text
                         USER
                          │
                          ▼
                 React + Vite Frontend
                          │
                          │ HTTPS REST API
                          ▼
                     FastAPI Backend
                          │
          ┌───────────────┼────────────────┐
          │               │                │
          ▼               ▼                ▼
   Authentication   Commerce Engine    AI Services
          │               │                │
          │        ┌──────┼──────┐         │
          │        ▼      ▼      ▼         │
          │     Products Orders Inventory  │
          │                                │
          │                         Buyer Agent
          │                                │
          │                         Merchant Agent
          │
          ▼
       PostgreSQL
```

---

# 🔄 24. Complete Haggle Commerce Loop

The complete system can be viewed as a continuous commerce feedback loop:

```text
                    CUSTOMER / USER
                           │
                           ▼
                     BUYER AGENT
                           │
                           │
                           ▼
                  NEGOTIATION REQUEST
                           │
                           ▼
                   MERCHANT AGENT
                           │
                           ▼
              DETERMINISTIC BUSINESS RULES
                           │
                      ┌────┼────┐
                      ▼    ▼    ▼
                    Price Inventory Margin
                      │    │    │
                      └────┼────┘
                           ▼
                   ACCEPT / COUNTER
                           │
                           ▼
                    ACCEPTED DEAL
                           │
                           ▼
                          CART
                           │
                           ▼
                       CHECKOUT
                           │
                           ▼
                        PAYMENT
                           │
                           ▼
                       ORDER DATA
                           │
                           ▼
                   MERCHANT ANALYTICS
                           │
                           ▼
                  AI OPTIMIZATION ENGINE
                           │
                      ┌────┼────┐
                      ▼    ▼    ▼
                   Bundles Restock Margin
                    Growth  Growth  Growth
                      │      │      │
                      └──────┼──────┘
                             ▼
                       ADMIN REVIEW
                             │
                             ▼
                       ADMIN APPROVAL
                             │
                             ▼
                     BUSINESS ACTION
```

This is the central architecture behind Haggle.

---

# 📁 25. Project Structure

```text
haggle/
│
├── backend/
│   ├── app/
│   │   ├── core/
│   │   │   └── config.py
│   │   │
│   │   ├── models/
│   │   │
│   │   ├── routers/
│   │   │
│   │   ├── schemas/
│   │   │
│   │   ├── services/
│   │   │   ├── negotiation/
│   │   │   ├── product_resolver.py
│   │   │   ├── merchant_insight_service.py
│   │   │   ├── customer_insight_service.py
│   │   │   ├── conversation_service.py
│   │   │   └── llm_service.py
│   │   │
│   │   ├── db/
│   │   └── main.py
│   │
│   ├── alembic/
│   │   ├── versions/
│   │   └── env.py
│   │
│   ├── scripts/
│   │   ├── seed.py
│   │   ├── create_admin.py
│   │   └── smoke_test.py
│   │
│   ├── tests/
│   │
│   ├── Dockerfile
│   ├── .dockerignore
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── pages/
│   │   ├── services/
│   │   └── App.jsx
│   │
│   ├── vercel.json
│   ├── package.json
│   └── vite.config.js
│
├── docs/
│   └── DEPLOYMENT.md
│
├── docker-compose.yml
├── render.yaml
└── README.md
```

---

# 🔌 26. API Overview

## Authentication

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
GET  /api/v1/auth/me
```

## Products

```text
GET /api/v1/products
GET /api/v1/products/{product_id}
```

## Negotiation

```text
POST /api/v1/negotiations
POST /api/v1/negotiations/{negotiation_id}/respond
POST /api/v1/negotiations/{negotiation_id}/cancel
```

## Orders

```text
POST /api/v1/orders
GET  /api/v1/orders/{order_id}
```

## Payments

```text
POST /api/v1/payments
POST /api/v1/payments/verify
```

## Merchant Bundles

```text
POST  /api/v1/merchants/{merchant_id}/bundles
GET   /api/v1/merchants/{merchant_id}/bundles
PATCH /api/v1/merchants/{merchant_id}/bundles/{bundle_id}
```

## Merchant Analytics

```text
GET /api/v1/merchants/{merchant_id}/analytics/overview
GET /api/v1/merchants/{merchant_id}/analytics/products
GET /api/v1/merchants/{merchant_id}/analytics/orders
```

## Merchant Growth Actions

```text
GET   /api/v1/merchants/{merchant_id}/growth-actions
GET   /api/v1/merchants/{merchant_id}/growth-actions/{action_id}
PATCH /api/v1/merchants/{merchant_id}/growth-actions/{action_id}
POST  /api/v1/merchants/{merchant_id}/growth-actions/{action_id}/execute
```

## Commerce Growth Actions

```text
GET /api/v1/commerce/{commerce_id}/growth-actions
```

---

# 🗄️ 27. PostgreSQL & Database Architecture

Haggle uses PostgreSQL as its production database.

SQLAlchemy provides the ORM/database abstraction.

Alembic manages production schema migrations.

```text
Application
     │
     ▼
SQLAlchemy
     │
     ▼
PostgreSQL
```

Production schema management:

```text
Alembic Migration
       ↓
PostgreSQL Schema
```

Production does not rely on:

```python
Base.metadata.create_all()
```

Production schema operations are exclusively handled through Alembic migrations.

---

# 🔄 28. Database Migration

Production migration flow:

```text
Code Change
     ↓
Alembic Migration
     ↓
Review Migration
     ↓
alembic upgrade head
     ↓
PostgreSQL
```

This prevents application startup from silently changing the production database schema.

---

# 🐳 29. Docker & Production Deployment

Haggle's backend is containerized for production.

The production image:

- Uses `python:3.12-slim`
- Installs dependencies without pip cache
- Runs as a non-root user
- Supports Render's dynamic `$PORT`
- Excludes development files
- Excludes `.env` files
- Excludes local databases
- Provides health-check support

Production architecture:

```text
GitHub
   │
   ├──────────────► Vercel
   │                   │
   │                   ▼
   │              React Frontend
   │                   │
   │                   ▼
   └──────────────► Render
                       │
                       ▼
                  FastAPI Backend
                       │
                       ▼
                  Neon PostgreSQL
```

---

# 🌐 30. Production Cloud Architecture

Haggle is prepared for deployment using:

- **Vercel** — React + Vite frontend
- **Render** — FastAPI backend
- **Neon** — Managed PostgreSQL
- **Google Gemini** — AI capabilities
- **Razorpay** — Payments
- **GitHub** — Source repository

External integrations:

```text
Render Backend
   ├──► Neon PostgreSQL
   ├──► Google Gemini API
   └──► Razorpay API
```

Frontend:

```text
Vercel
   │
   ▼
React + Vite
   │
   ▼
Render Backend
```

---

# 🔑 31. Environment Variables

## Backend Only

Typical backend environment variables include:

```text
ENVIRONMENT
DATABASE_URL
JWT_SECRET
RAZORPAY_KEY_ID
RAZORPAY_KEY_SECRET
GEMINI_API_KEY
CORS_ALLOWED_ORIGINS
```

These must remain server-side.

## Frontend Public Variables

```text
VITE_API_BASE_URL
VITE_RAZORPAY_KEY_ID
```

The following must **NEVER** be exposed through frontend `VITE_*` variables:

```text
DATABASE_URL
JWT_SECRET
RAZORPAY_KEY_SECRET
GEMINI_API_KEY
```

---

# 🔐 32. Production Security

Haggle follows a defense-in-depth security model:

```text
HTTPS
  ↓
CORS
  ↓
Request Size Limits
  ↓
Rate Limiting
  ↓
JWT Authentication
  ↓
Role Authorization
  ↓
Resource Ownership
  ↓
Business Rules
  ↓
Database Transactions
  ↓
PostgreSQL
```

Production security includes:

- JWT authentication
- PBKDF2-SHA256 password hashing
- Password validation
- Token expiration
- Minimal JWT claims
- Constant-time password comparison
- Anti-IDOR protection
- Role-based authorization
- Merchant isolation
- Commerce isolation
- Customer ownership validation
- Strict CORS
- Security headers
- Request IDs
- Structured logging
- Token/query sanitization
- Request body size limits
- Authentication rate limiting
- Payment endpoint protection
- Production Razorpay validation
- Generic production errors
- No hardcoded secrets

---

# 🛡️ 33. Production Seed Protection

Demo/test data must never be inserted into production.

When:

```text
ENVIRONMENT=production
```

the seed process is blocked.

Production will not automatically create:

- Demo commerce
- Demo merchants
- Demo products
- Demo inventory
- Demo policies
- Demo bundles
- Demo users
- Demo accounts

This protects production databases from accidental test data injection.

---

# ⚡ 34. Health & Readiness

Haggle exposes health endpoints for deployment infrastructure and operational checks.

```text
GET /health
GET /ready
```

### `/health`

Used to determine whether the application process is alive.

### `/ready`

Used to determine whether the application is ready to serve requests and its required dependencies are available.

A non-destructive smoke-test utility is also provided:

```text
backend/scripts/smoke_test.py
```

The smoke test does not:

- Create orders
- Modify inventory
- Execute payments
- Create bundles
- Execute merchant actions

---

# 🧪 35. Testing

Haggle has an extensive automated backend test suite covering:

- Authentication
- Authorization
- IDOR protection
- Negotiation
- Quantity negotiation
- Product resolution
- Transaction lifecycle
- Payment verification
- Inventory
- Concurrency
- Bundles
- Cross-merchant checkout
- Merchant analytics
- Inventory analytics
- Growth actions
- Customer recommendations
- Security hardening
- PostgreSQL compatibility
- Production configuration
- Deployment safeguards

Current verified baseline:

```text
Backend Tests: 385 / 385 passed
Pass Rate: 100%
```

Frontend production build:

```text
Vite Production Build
0 errors
```

Secret scanning:

```text
0 committed secrets
```

---

# 🧪 36. Local Development

## Backend

```bash
cd backend
pip install -r requirements.txt
```

Configure the appropriate environment variables.

Start the backend:

```bash
uvicorn app.main:app --reload
```

Backend:

```text
http://localhost:8000
```

Health:

```text
http://localhost:8000/health
```

Readiness:

```text
http://localhost:8000/ready
```

---

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend:

```text
http://localhost:5173
```

---

# 🐘 37. Local PostgreSQL

PostgreSQL can be run locally using Docker.

```bash
docker compose up -d postgres
```

The application uses the configured:

```text
DATABASE_URL
```

for database connectivity.

Production schema changes should be performed using:

```bash
cd backend
alembic upgrade head
```

---

# 📈 38. Project Evolution

Haggle was developed through multiple engineering phases.

### Phase 1 — Project Foundation & Core Commerce
- Set up the React + FastAPI architecture.
- Implemented core product, user, and commerce workflows.

### Phase 2 — Product Catalog & Merchant Management
- Added product catalog and merchant-side product management.
- Implemented inventory and product administration.

### Phase 3 — AI-Assisted Negotiation
- Introduced Buyer and Merchant Agents.
- Enabled natural-language product negotiation.

### Phase 4 — Deterministic Negotiation & Business Rules
- Added backend-controlled negotiation rules.
- Implemented ACCEPT, COUNTER, and REJECT decisions with negotiation state.

### Phase 5 — Cart, Orders & Payment
- Added cart and order workflows.
- Integrated Razorpay with backend payment verification.
- Added inventory updates after successful transactions.

### Phase 6C — Quantity-Aware Negotiation

Implemented:

- Natural-language quantity extraction
- Inventory validation
- Deterministic pricing
- Margin floors
- Maximum order limits
- Multi-turn quantity persistence
- Negotiation auditing

### Phase 7 — Transaction Lifecycle

Implemented:

- Accepted negotiation as authoritative source
- Order creation
- Inventory reservation
- Razorpay integration
- Payment verification
- Payment failure handling
- Inventory completion

### Phase 8 — Negotiation UX & Product Intelligence

Implemented:

- Negotiation cancellation
- Bundle offer state
- Stale-offer protection
- Product resolution
- Product details
- Cart integration
- Bundle navigation

### Phase 9 — Merchant Intelligence

Implemented:

- Merchant analytics
- Negotiation analytics
- Inventory analytics
- Bundle opportunity detection
- AI merchant insights

### Phase 10 — Merchant Growth Actions

Implemented:

- Smart merchant actions
- Bundle activation
- Margin optimization
- Restock recommendations
- Human approval workflow

### Phase 11 — Commerce Marketplace

Implemented:

- Multi-merchant commerce
- Cross-merchant bundles
- Bundle checkout
- Revenue allocation
- Commerce-level operations

### Phase 12 — AI Growth & Action Center

Implemented:

- Growth action model
- AI explanations
- Deterministic recommendations
- Admin approval
- Action execution
- Action lifecycle management

### Phase 13 — Customer Intelligence

Implemented:

- Personalized recommendations
- Bundle recommendations
- Frequently bought together
- Better deal detection
- Haggle opportunities
- Customer savings

### Phase 14A — PostgreSQL Migration

Implemented:

- SQLite → PostgreSQL migration
- Alembic migrations
- Connection pooling
- PostgreSQL compatibility
- Row-level locking
- Concurrency testing
- Data migration

### Phase 14B — Security Hardening

Implemented:

- JWT authentication
- PBKDF2 password hashing
- Multi-tenant authorization
- Anti-IDOR protection
- Customer ownership
- Merchant isolation
- Commerce authorization
- Production authentication enforcement
- Razorpay security
- Rate limiting
- Security headers
- Structured logging

### Phase 14C — Production Preparation

Implemented:

- Production Dockerfile
- Non-root container
- Render Blueprint
- Vercel SPA routing
- Production startup hardening
- Production seed protection
- PostgreSQL-only production validation
- Razorpay credential validation
- Smoke testing
- Deployment documentation

---

# 🎯 39. Key Design Principles

## 1. AI Assists, Backend Decides

AI handles language, communication, agent interaction, and explanations.

The backend determines authoritative business outcomes.

## 2. Buyer Agent and Merchant Agent

The Buyer Agent represents the customer's intent.

The Merchant Agent represents the merchant-side negotiation context.

Neither agent is an authentication role.

## 3. Database Is the Source of Truth

Orders, inventory, prices, ownership, and transaction state are derived from authoritative backend/database state.

## 4. Human-in-the-Loop Merchant Actions

AI recommendations require admin/merchant-side approval before execution.

## 5. Backend Security Is Authoritative

Frontend restrictions are UX mechanisms, not security boundaries.

## 6. Tenant Isolation

Customer, merchant, and commerce data are isolated according to ownership and role.

## 7. Idempotency

Important transaction operations are designed to avoid duplicate effects.

## 8. Concurrency Safety

Inventory-sensitive operations use database transactions and row-level locking.

## 9. AI Efficiency

LLM calls are avoided when deterministic responses are sufficient.

## 10. Production Schema Discipline

Production schema changes are handled exclusively through Alembic.

## 11. Financial Integrity

The client cannot dictate authoritative prices, discounts, order totals, inventory state, or payment amounts.

---

# 🏆 40. What Makes Haggle Different?

Traditional e-commerce:

```text
Fixed Price
     ↓
Buy
     ↓
Checkout
```

Haggle:

```text
Customer Intent
       ↓
   Buyer Agent
       ↕
 Merchant Agent
       ↓
  Negotiation
       ↓
 Personalized Deal
       ↓
    Checkout
       ↓
Commerce Intelligence
       ↓
  AI Optimization
       ↓
 Admin Decision
```

Haggle turns commerce into a **continuous intelligent feedback loop**.

### Customers get

- Interactive shopping
- Natural-language negotiation
- Better deals
- Personalized recommendations
- Bundle savings

### Admin / Merchant Side gets

- Negotiation analytics
- Inventory intelligence
- Bundle opportunities
- Growth recommendations
- AI-assisted optimization
- Human-controlled business actions

---

# 🔄 41. The Haggle Intelligence Loop

The complete vision can be summarized as:

```text
                     ┌──────────────────┐
                     │  CUSTOMER / USER │
                     └────────┬─────────┘
                              │
                              ▼
                     ┌──────────────────┐
                     │   BUYER AGENT    │
                     └────────┬─────────┘
                              │
                              │ Negotiation
                              ▼
                     ┌──────────────────┐
                     │ MERCHANT AGENT   │
                     └────────┬─────────┘
                              │
                              ▼
                   ┌───────────────────────┐
                   │ DETERMINISTIC ENGINE │
                   └───────────┬───────────┘
                               │
                               ▼
                         ACCEPTED DEAL
                               │
                               ▼
                           TRANSACTION
                               │
                               ▼
                         COMMERCE DATA
                               │
                               ▼
                     ┌──────────────────┐
                     │ AI OPTIMIZATION  │
                     └────────┬─────────┘
                              │
                    ┌─────────┼─────────┐
                    ▼         ▼         ▼
                 Bundles   Restock    Margin
                 Growth     Growth     Growth
                    │         │         │
                    └─────────┼─────────┘
                              ▼
                        ADMIN REVIEW
                              │
                              ▼
                       ADMIN APPROVAL
                              │
                              ▼
                       BUSINESS ACTION
                              │
                              ▼
                       New Commerce Data
```

This creates a feedback loop where commerce activity can continuously improve the customer and merchant experience.

---

# 🗺️ 42. Future Roadmap

Potential future improvements include:

- Distributed AI caching using Redis
- More advanced agent orchestration
- Streaming agent-to-agent negotiation
- Voice-based commerce negotiation
- Multi-product negotiation
- Dynamic customer preferences
- Advanced merchant forecasting
- More sophisticated recommendation models
- Event-driven analytics pipelines
- Distributed task processing
- Real-time merchant notifications
- Advanced observability and tracing

---

# 🛠️ Technology Stack

## Frontend

- React
- Vite
- JavaScript
- CSS
- REST API integration

## Backend

- Python
- FastAPI
- SQLAlchemy
- Alembic
- Pydantic

## Database

- PostgreSQL
- SQLite development compatibility

## AI

- Google Gemini
- LLM abstraction layer
- Buyer Agent
- Merchant Agent
- Deterministic commerce engines

## Payments

- Razorpay

## Authentication

- JWT
- PBKDF2-SHA256 password hashing
- Role-based authorization
- USER / ADMIN access model

## Infrastructure

- Docker
- Vercel
- Render
- Neon PostgreSQL
- GitHub

---

# 📚 Documentation

Deployment documentation:

```text
docs/DEPLOYMENT.md
```

The deployment guide covers:

- Production architecture
- Neon PostgreSQL setup
- Render backend setup
- Vercel frontend setup
- Environment variables
- Alembic migrations
- Admin bootstrapping
- Smoke testing
- Production verification
- Rollback strategy

---

# 📋 Production Verification

Current verified baseline:

```text
Backend Tests        385 / 385 PASS
Frontend Build        PASS
Frontend Errors       0
Committed Secrets     0
Database              PostgreSQL
Production Schema     Alembic
Production Seeding    Disabled
```

---

# 🎥 Demo Flow

A typical Haggle demonstration follows this sequence:

```text
1. User Browses Products
       ↓
2. User Selects Product
       ↓
3. User Starts Haggle
       ↓
4. Buyer Agent Understands Intent
       ↓
5. Merchant Agent Evaluates Request
       ↓
6. Agents Negotiate
       ↓
7. Deal Accepted
       ↓
8. Add Negotiated Deal to Cart
       ↓
9. Checkout
       ↓
10. Payment Verification
       ↓
11. Inventory Update
       ↓
12. Merchant Analytics
       ↓
13. AI Growth Recommendation
       ↓
14. Admin Review
       ↓
15. Admin Approval
       ↓
16. Optimization Action
```

---

# 🌟 Vision

Haggle's vision is to move e-commerce from:

> **"Search → Click → Buy"**

toward:

> **"Understand → Negotiate → Personalize → Transact → Optimize."**

By allowing intelligent agents to represent both sides of a transaction while keeping business-critical operations deterministic and secure, Haggle aims to create a more adaptive, transparent, and intelligent commerce experience.

---

# 👨‍💻 Project

**Haggle — Agentic AI Commerce Platform**

> **Where buyers negotiate, merchants optimize, and AI connects the two.**
