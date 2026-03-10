# CompliGraph — Compliance Knowledge Graph RAG

A Graph Retrieval-Augmented Generation (Graph RAG) system for querying compliance and regulatory documents. Upload any RDF/OWL ontology (`.ttl` file), ask natural-language questions, and get cited answers backed by a live knowledge graph visualization.

**Built with:** FastAPI · Neo4j · Voyage AI · Anthropic Claude · React · Vite

![Architecture](https://img.shields.io/badge/stack-FastAPI%20%7C%20Neo4j%20%7C%20Claude-blue)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)
![Node](https://img.shields.io/badge/node-18%2B-green)

---

## Table of Contents

1. [What It Does](#what-it-does)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [API Keys Setup](#api-keys-setup)
5. [Project Setup](#project-setup)
6. [Running the App](#running-the-app)
7. [Ingesting Your Data](#ingesting-your-data)
8. [Using the UI](#using-the-ui)
9. [Project Structure](#project-structure)
10. [Configuration Reference](#configuration-reference)
11. [Troubleshooting](#troubleshooting)

---

## What It Does

CompliGraph turns any compliance or regulatory document modelled as an RDF/OWL ontology into an interactive, queryable knowledge graph. You upload a Turtle (`.ttl`) file. The system:

1. **Parses** the OWL/RDF graph into nodes and relationships
2. **Embeds** each node's text using Voyage AI (semantic vector search)
3. **Stores** everything in Neo4j (graph database + vector index)
4. **Answers questions** by retrieving the most relevant nodes via vector similarity, expanding their graph neighbourhood (1–2 hops), building context, then asking Claude to synthesize a grounded answer

Every answer comes with **numbered citations** showing which ontology nodes were retrieved, their relevance score, and the exact text chunk used — plus a live force-directed graph visualization that highlights the relevant subgraph.

### Example use cases

| Domain | Sample questions |
|---|---|
| **Banking regulation** | What is the commission rate for physical receipt transactions? |
| **AML / KYC** | What triggers CDD for walk-in customers? |
| **Data privacy** | When is re-verification of identity required? |
| **Tax compliance** | Which GST code applies to agency commission services? |
| **Any regulatory domain** | Bring your own `.ttl` ontology and query it immediately |

The included sample ontology covers RBI agency commission rules and KYC/CIP guidelines, but the system is fully domain-agnostic — any well-structured OWL ontology works.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        React Frontend                           │
│   ChatPanel ──→ MessageBubble (citations)                       │
│   GraphPanel ──→ GraphCanvas (force-directed graph)             │
│   StatusBar ──→ IngestionPanel (upload + progress)              │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTP (Vite proxy)
┌────────────────────────▼────────────────────────────────────────┐
│                       FastAPI Backend                           │
│                                                                 │
│  POST /api/query                                                │
│    1. VectorSearcher ──→ Voyage AI embed query                  │
│    2.               ──→ Neo4j vector index (top-K matches)      │
│    3. GraphExpander  ──→ BFS 1-2 hops from seed nodes          │
│    4. ContextBuilder ──→ Formats subgraph as structured text    │
│    5. ClaudeClient   ──→ Anthropic claude-sonnet-4-6           │
│    6.               ──→ {answer, sources, subgraph, tokens}     │
│                                                                 │
│  POST /api/ingest (background job)                              │
│    TTLParser ──→ NodeEmbedder ──→ Neo4jLoader                   │
└────────────────────────┬────────────────────────────────────────┘
                         │ Bolt protocol
┌────────────────────────▼────────────────────────────────────────┐
│                    Neo4j 5.18 (Docker)                          │
│    Node store + Vector index (512-dim cosine similarity)        │
└─────────────────────────────────────────────────────────────────┘
```

**Data flow for a query:**

```
User question
  → embed with Voyage AI (query mode)
  → search Neo4j vector index (top-5 nodes)
  → expand subgraph 1-2 hops (BFS, max 30 nodes)
  → build structured text context
  → Claude generates cited answer
  → frontend renders answer + subgraph visualization
```

---

## Prerequisites

Install the following before starting:

### 1. Docker Desktop
Download from [docker.com/get-started](https://www.docker.com/get-started). Required to run Neo4j.

Verify:
```bash
docker --version
# Docker version 24.x.x or later
```

### 2. Python 3.9 or later
Download from [python.org/downloads](https://www.python.org/downloads/).

Verify:
```bash
python3 --version
# Python 3.9.x or later
```

### 3. Node.js 18 or later
Download from [nodejs.org](https://nodejs.org/) (choose the LTS version).

Verify:
```bash
node --version
# v18.x.x or later
npm --version
```

### 4. Git
Likely already installed. Verify:
```bash
git --version
```

---

## API Keys Setup

You need two API keys. Both have free tiers sufficient to get started.

### Anthropic API Key (Claude LLM)

1. Go to [console.anthropic.com](https://console.anthropic.com)
2. Sign up / log in
3. Click **API Keys** in the left sidebar
4. Click **Create Key**, give it a name, copy the key (starts with `sk-ant-`)
5. **Add billing credits:** Go to **Billing** → **Add credits** (minimum $5)
   > The API requires a credit balance even for testing. Without credits, queries will fail with a "credit balance too low" error.

### Voyage AI API Key (Embeddings)

1. Go to [dash.voyageai.com](https://dash.voyageai.com)
2. Sign up / log in
3. Go to **API Keys** → **Create new key**
4. Copy the key (starts with `pa-`)
   > Voyage AI has a generous free tier (50M tokens/month) — no billing needed to start.

---

## Project Setup

### Step 1: Clone the repository

```bash
git clone https://github.com/sudheermenon369/compligraph.git
cd compligraph
```

### Step 2: Create your environment file

Copy the example and fill in your API keys:

```bash
cp .env.example .env
```

Open `.env` in any text editor and fill in your values:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here       # choose any password
ANTHROPIC_API_KEY=sk-ant-...            # from console.anthropic.com
VOYAGE_API_KEY=pa-...                   # from dash.voyageai.com
TTL_PATH=../rbi_circular_ontology.ttl   # path to your TTL file
APP_ENV=development
LOG_LEVEL=INFO
```

> **Security note:** The `.env` file is in `.gitignore` and will never be committed to git. Never share this file.

### Step 3: Start Neo4j with Docker

```bash
docker compose up -d
```

This starts Neo4j in the background. Wait about 40 seconds for it to fully initialize.

Verify it's running:
```bash
docker compose ps
# Should show: rbi_neo4j  Up  0.0.0.0:7474->7474/tcp, 0.0.0.0:7687->7687/tcp
```

You can also open the Neo4j Browser at [http://localhost:7474](http://localhost:7474) (login: `neo4j` / your password).

### Step 4: Install Python dependencies

From the project root:

```bash
cd backend
pip install -r ../requirements.txt
```

> **Tip:** If you want to keep dependencies isolated, create a virtual environment first:
> ```bash
> python3 -m venv .venv
> source .venv/bin/activate   # on Windows: .venv\Scripts\activate
> pip install -r ../requirements.txt
> ```

### Step 5: Install frontend dependencies

```bash
cd ../frontend
npm install
```

---

## Running the App

You need three things running: Neo4j (already started in Docker), the backend, and the frontend.

### Terminal 1 — Backend

```bash
cd backend
uvicorn main:app --reload --port 8000
```

You should see:
```
INFO:     Started server process
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

Verify the backend is healthy:
```bash
curl http://localhost:8000/health
# {"status":"ok","neo4j_connected":true,"node_count":0,"vector_index_ready":false}
```

`node_count: 0` is expected before ingestion.

### Terminal 2 — Frontend

```bash
cd frontend
npm run dev
```

You should see:
```
  VITE v5.x.x  ready in xxx ms
  ➜  Local:   http://localhost:5173/
```

Open [http://localhost:5173](http://localhost:5173) in your browser.

The status bar at the top should show **Neo4j connected**.

---

## Ingesting Your Data

Before you can ask questions, you need to load your compliance ontology (`.ttl` file) into Neo4j. This can be done via the UI or the CLI.

### Option A: Via the Web UI (recommended for first-time)

1. Open [http://localhost:5173](http://localhost:5173)
2. Click **Upload new TTL** in the top-right corner
3. Select your `.ttl` file (the included `rbi_circular_ontology.ttl` is a good starting point)
4. A progress modal will appear showing each stage:
   - **Parsing** — RDF triples extracted from the TTL
   - **Embedding** — Voyage AI generates vectors for each node
   - **Loading** — Nodes and relationships written to Neo4j
   - **Indexing** — Vector index built
5. When complete, the graph panel refreshes automatically

> **Note:** Uploading a new file **replaces** all existing data. To combine multiple TTL files, see [Multi-TTL Ingestion](#multi-ttl-ingestion) below.

### Option B: Via the CLI (faster for development)

From the `backend/` directory:

```bash
# Ingest the default TTL (set by TTL_PATH in .env)
python -m ingestion.run_ingestion

# Ingest a specific file
python -m ingestion.run_ingestion --ttl /path/to/your/ontology.ttl

# Ingest multiple TTL files (first wipes, subsequent append)
python -m ingestion.run_ingestion --ttl file1.ttl --ttl file2.ttl
```

Expected output:
```
Parsing TTL...
  → 48 nodes, 6 relationships parsed
Embedding 48 nodes...
  → 48 embeddings generated (512-dim, cosine)
Loading into Neo4j...
  → 48 nodes upserted
  → 6 relationships created
Building vector index...
  → Vector index ready
Ingestion complete.
```

### Multi-TTL Ingestion

If your compliance domain spans multiple ontologies (e.g., one TTL for commission rules and another for KYC/AML guidelines), ingest them together so queries can draw from all of them:

**Via CLI:**
```bash
python -m ingestion.run_ingestion \
  --ttl commission_rules.ttl \
  --ttl kyc_guidelines.ttl \
  --ttl aml_policies.ttl
```

**Via UI:** Upload files one at a time (each upload replaces all data).
For multi-TTL, use the CLI approach above.

> The parser auto-detects namespace prefixes from each TTL, so files with different ontology namespaces work correctly without any configuration.

---

## Using the UI

### Chat Panel (left)

- Type a question in the input box and press **Enter** (or click **Send**)
- Press **Shift+Enter** for a new line within your message
- Sample query suggestions appear when the chat is empty — click any to run it
- Each answer shows **numbered citations** below it:
  - `[1]`, `[2]`, ... — reference number
  - Blue label — the node name (click to highlight it in the graph)
  - `64%` — relevance score
  - Indented text — the exact text chunk retrieved from that node

### Graph Panel (right)

- Shows the full knowledge graph on load
- After a query, zooms into the **relevant subgraph** for that answer
- **Orange nodes** = seed nodes (direct vector matches for your question)
- **Other colours** = node types (see legend at bottom-left)
- **Hover** over a node to see its properties in a tooltip
- **Click** a node to expand its neighbourhood (explore mode)
- Clicking a citation label in the chat panel highlights the matching node in amber

### Status Bar (top)

- Green dot = Neo4j connected and vector index ready
- Node count shows how many nodes are in the graph
- **Upload new TTL** button to replace the knowledge base

---

## Project Structure

```
compligraph/
├── .env.example               # Environment variable template
├── .gitignore
├── docker-compose.yml         # Neo4j Docker service
├── requirements.txt           # Python dependencies
├── rbi_circular_ontology.ttl  # Sample compliance ontology (742 lines)
│
├── backend/
│   ├── main.py                # FastAPI app entry point
│   ├── config.py              # Settings (pydantic-settings)
│   ├── models.py              # Pydantic request/response models
│   │
│   ├── api/
│   │   ├── routes_health.py   # GET /health, GET /api/schema
│   │   ├── routes_query.py    # POST /api/query
│   │   ├── routes_ingest.py   # POST /api/ingest, GET /api/ingest/status/:id
│   │   └── routes_graph.py    # GET /api/graph/nodes, GET /api/graph/explore
│   │
│   ├── graphrag/
│   │   ├── pipeline.py        # Orchestrates the full RAG query flow
│   │   ├── vector_search.py   # Voyage AI embedding + Neo4j vector index query
│   │   ├── graph_expander.py  # BFS subgraph expansion (1-2 hops)
│   │   └── context_builder.py # Formats subgraph as text context for Claude
│   │
│   ├── ingestion/
│   │   ├── ttl_parser.py      # RDF/Turtle → nodes + relationships
│   │   ├── embedder.py        # Voyage AI voyage-3-lite (512-dim)
│   │   ├── neo4j_loader.py    # Batch write nodes/rels + build indexes
│   │   └── run_ingestion.py   # CLI ingestion entry point
│   │
│   └── llm/
│       └── claude_client.py   # Anthropic Claude API client
│
└── frontend/
    ├── vite.config.js         # Vite config (port 5173, proxy to :8000)
    ├── package.json
    ├── index.html
    └── src/
        ├── main.jsx
        ├── App.jsx            # Root component + state management
        ├── api/client.js      # Axios HTTP client
        ├── components/
        │   ├── ChatPanel.jsx
        │   ├── MessageBubble.jsx
        │   ├── GraphPanel.jsx
        │   ├── GraphCanvas.jsx
        │   ├── IngestionPanel.jsx
        │   ├── StatusBar.jsx
        │   └── NodeTooltip.jsx
        └── styles/main.css
```

---

## Configuration Reference

All configuration lives in `.env`. The backend reads it via `config.py` (pydantic-settings).

| Variable | Default | Description |
|---|---|---|
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j Bolt connection URI |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | *(required)* | Neo4j password (set on first Docker start) |
| `ANTHROPIC_API_KEY` | *(required)* | Anthropic API key (`sk-ant-...`) |
| `VOYAGE_API_KEY` | *(required)* | Voyage AI API key (`pa-...`) |
| `TTL_PATH` | `../rbi_circular_ontology.ttl` | Default TTL file for CLI ingestion |
| `APP_ENV` | `development` | `development` or `production` |
| `LOG_LEVEL` | `INFO` | Python log level |
| `TOP_K_VECTOR` | `5` | How many seed nodes to retrieve per query |
| `GRAPH_HOPS` | `2` | BFS depth for graph expansion |
| `MAX_SUBGRAPH_NODES` | `30` | Maximum nodes in a query subgraph |

---

## Troubleshooting

### Neo4j won't start

```bash
# Check Docker logs
docker compose logs neo4j

# Common fix: port conflict (something already on 7474 or 7687)
lsof -i :7474
lsof -i :7687
# Kill the conflicting process, then: docker compose up -d
```

### "Credit balance too low" error

- Log in to [console.anthropic.com](https://console.anthropic.com) → **Billing** → **Add credits**
- Make sure you're adding credits to the same account whose API key is in `.env`
- Restart the backend after updating the key: `Ctrl+C` → `uvicorn main:app --reload --port 8000`

### "No nodes returned" after ingestion

The TTL parser auto-detects your ontology's namespace prefix. If you get 0 nodes:

1. Open your `.ttl` file and check the `@prefix` declarations at the top
2. Make sure your domain prefix is declared (e.g., `@prefix myns: <https://example.org/ontology#>`)
3. Check that your instances use `rdf:type` with classes from that namespace

```bash
# Count classes and instances in your TTL
grep -c "rdf:type" your_ontology.ttl
grep -c "@prefix" your_ontology.ttl
```

### Frontend shows "Neo4j disconnected"

1. Verify Neo4j is running: `docker compose ps`
2. Verify the backend is running: `curl http://localhost:8000/health`
3. Check `.env` has correct `NEO4J_PASSWORD` matching what was set when you first ran `docker compose up`
4. If you changed the password: `docker compose down -v` (wipes data) then `docker compose up -d`

### Graph shows nothing after a query

This usually means the vector index is not ready. Check:

```bash
curl http://localhost:8000/health
# Look for: "vector_index_ready": true
```

If `false`, re-run ingestion. The vector index is built during ingestion.

### `pip install` fails on `numpy` or `voyageai`

Make sure you're using Python 3.9+:
```bash
python3 --version
```

On macOS with multiple Python versions:
```bash
python3.9 -m pip install -r requirements.txt
# or with virtual environment:
python3.9 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### `npm run dev` fails with "node: No such file or directory"

Your shell doesn't have Node.js on PATH. If you installed Node via `nvm`:

```bash
# Add to ~/.zshrc or ~/.bashrc:
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"

# Then reload your shell:
source ~/.zshrc   # or source ~/.bashrc

# Verify:
node --version
```

### Vite proxy error (API calls fail in browser)

The frontend proxies `/api/*` and `/health` to `http://localhost:8000` via `vite.config.js`. If API calls fail:

1. Ensure the backend is running on port 8000
2. Check `vite.config.js` proxy settings match your backend port
3. Try a direct API call: `curl http://localhost:8000/health`

---

## Adapting to Your Own Compliance Domain

CompliGraph works with any OWL/RDF ontology in Turtle (`.ttl`) format. No code changes are needed to switch domains.

**What makes a node queryable:**
- Has a meaningful `rdfs:label` (used as the node's display name)
- Has `rdfs:comment` or domain properties with text content (used for embeddings)
- Is connected via `rdf:type` to a domain class

**Tips for best results:**
- Use descriptive `rdfs:comment` annotations on both classes and instances
- Name your instances clearly (`rdfs:label "Physical Receipt Commission Rule"` is better than `rdfs:label "Rule1"`)
- Group related concepts with explicit OWL relationships (not just `rdf:type`)

**Tuning the LLM for your domain:**
The system prompt in `backend/llm/claude_client.py` provides Claude with domain context. For best accuracy on a new domain, update `SYSTEM_PROMPT` in that file with relevant terminology, acronyms, and domain-specific guidance.

---

## License

MIT
