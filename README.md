# AI Medical Hub

An intelligent healthcare support platform that streamlines patient-doctor interactions using AI-powered triage, agentic chatbots, and real-time chat.

## Table of Contents

- [About The Project](#about-the-project)
- [Features](#features)
- [User Roles & Capabilities](#user-roles--capabilities)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
- [Usage](#usage)
- [Project Structure](#project-structure)

## About The Project

### Problem Statement

Many people delay seeking medical consultation due to travel inconvenience, long wait times, and busy schedules—causing treatable conditions to worsen while overloading hospitals with non-urgent cases.
There is a need for an accessible platform that delivers timely AI-guided urgency assessment and connects patients with doctors remotely when professional care is required.

### Solution

AI Medical Hub bridges the gap between patients and healthcare providers by combining automated AI symptom triage with real-time doctor consultation. Patients receive instant AI-guided guidance and urgency assessment, while doctors and admins get structured SOAP clinical reports, smart ticket routing, and a specialized AI assistant to streamline diagnosis and case resolution.

## Features

- **AI Analysis**: Automatically analyzes patient tickets to estimate urgency and suggest relevant specialists.
- **Clinical Reports (SOAP)**: Generates professional medical summaries for admins and doctors using the SOAP format:
  - **Subjective (S)**: Patient's complaints, history, and reported symptoms.
  - **Objective (O)**: Direct observations, including photos or exam findings.
  - **Assessment (A)**: Professional AI analysis and likely diagnosis.
  - **Plan (P)**: Recommended treatment, tests ordered, and follow-up advice.
- **Real-time Chat**: Integrated messaging between patients and doctors using **FastAPI WebSockets**.
- **Streaming AI Responses**: Delivers real-time, token-by-token AI chatbot responses using HTTP Server-Sent Events (SSE) for a fast and highly responsive user experience.
- **Smart Routing**: Directs tickets to the appropriate personnel based on AI analysis.
- **Agentic Chatbots (Dual Agents)**: State-of-the-art medical assistants powered by **LangGraph**, tailored to user roles:
  - **Patient Agent**: Provides personalized medical assistance and symptom checking for patients.
  - **Doctor Agent**: A specialized assistant for doctors equipped with tools to:
    - Find actionable/closable tickets (Smart Close)
    - Autonomously generate clinical reports (SOAP)
    - Resolve tickets directly via chat commands
  - **Thread-Based Persistence**: Uses LangGraph's **MongoDBSaver** checkpointer to automatically save and resume conversation states across sessions, securely mapped to individual users.
  - **Fault Tolerance**: The persistence layer ensures that even if the server restarts or crashes, the agentic workflow can resume execution from the exact last checkpoint without losing state progress.
  - **Short-Term Memory (STM)**: Maintains granular conversation context within a thread, allowing agents to remember medical queries and previous instructions in real-time.

## User Roles & Capabilities

### 🏥 Patient

- Create support tickets describing their symptoms.
- Chat with assigned doctors in real-time.
- Consult the Patient AI Assistant for symptom guidance.
- View status of their active cases.

### 👨‍⚕️ Doctor

- Receive assigned tickets based on specialization.
- Live chat with patients to diagnose issues.
- **One-Click Report Generation**: Generate an AI SOAP summary at the end of a consultation.
- Use the Doctor AI Assistant to find closable tickets, generate reports, and resolve cases.
- Mark tickets as resolved.

### 🛡️ Admin

- **Dashboard Overview**: View platform stats (Total Patients, Doctors, Tickets).
- **Manage Doctors**: View and manage registered specialists.
- **Medical Reports**: Browse all AI-generated reports.

## Tech Stack

### Backend

- **Runtime**: Python (>= 3.12)
- **Framework**: FastAPI
- **Database**: MongoDB with Beanie ODM & Motor
- **AI / LLM & Orchestration**: LangGraph, LangChain, Groq, Google Gemini (Embeddings), Pinecone, Tavily
- **Real-time**: FastAPI WebSockets & Server-Sent Events (SSE)
- **Authentication**: JWT (`python-jose`) + `passlib[bcrypt]` with HTTP-only cookies

### Frontend

- **Library**: React 19
- **Build Tool**: Vite
- **Styling**: Tailwind CSS + DaisyUI
- **Routing**: React Router DOM
- **Data Fetching**: Axios
- **UI & Animations**: Framer Motion, Lucide React, React Markdown

## Getting Started

### Prerequisites

- Python 3.12 or higher (with `uv` or `pip`)
- Node.js (v18 or higher) and npm
- MongoDB (local or Atlas instance)
- API keys for Groq, Google Gemini, Pinecone, and Tavily

### Installation

1. **Clone the repository**

   ```bash
   git clone https://github.com/kiran20052002/AI-Medical-Triage-Hub.git
   cd AI-Medical-Triage-Hub
   ```

2. **Set up Backend**

   ```bash
   cd backend
   pip install -r requirements.txt
   ```

   Create a `.env` file in the `backend` directory (see [`.env.example`](./backend/.env.example)):

   ```env
   MONGO_URI=your_mongodb_connection_string
   JWT_SECRET=your_jwt_secret
   GEMINI_API_KEY=your_gemini_api_key
   GROQ_API_KEY=your_groq_api_key
   PINECONE_API_KEY=your_pinecone_api_key
   PINECONE_INDEX_NAME=your_pinecone_index_name
   TAVILY_API_KEY=your_tavily_api_key
   ADMIN_EMAIL=admin@example.com
   ADMIN_PASSWORD=your_admin_password
   ACCESS_TOKEN_EXPIRE_MINUTES=30
   REFRESH_TOKEN_EXPIRE_DAYS=7
   FRONTEND_URL=http://localhost:5173
   ```

3. **Set up Frontend**

   ```bash
   cd ../frontend
   npm install
   ```

   Create a `.env` file in the `frontend` directory:

   ```env
   VITE_API_BASE_URL=http://localhost:8000
   ```

4. **Run the application**
   - Start Backend:
     ```bash
     cd backend
     uvicorn app.main:app --reload
     ```
   - Start Frontend (in a new terminal):
     ```bash
     cd frontend
     npm run dev
     ```

## Usage

1. Open your browser and go to `http://localhost:5173`
2. Sign up as a patient or log in as a patient, doctor, or admin
3. Start exploring features:
   - Chat with the **AI Assistant** for instant symptom triage and guidance
   - Submit support tickets and get automatically routed to a specialist
   - Communicate with your assigned doctor via **real-time chat**
   - Review AI-generated **SOAP clinical reports** and manage cases from your dashboard

## Project Structure

```
AI-Medical-Triage-Hub/
├── backend/                  # FastAPI REST & WebSocket API
│   ├── app/
│   │   ├── config/           # Database & app configuration
│   │   ├── routers/          # API route handlers (auth, tickets, chat, chatbot, reports, admin)
│   │   ├── utils/            # Auth helpers, LangGraph agents & tools
│   │   ├── dependencies.py   # Auth dependencies & token refresh
│   │   ├── main.py           # FastAPI & WebSocket entry point
│   │   └── models.py         # Beanie MongoDB document models
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                 # React + Vite application
│   ├── src/
│   │   ├── assets/           # Static assets
│   │   ├── components/       # Reusable React components
│   │   ├── context/          # Auth & app context providers
│   │   ├── pages/            # Application pages & dashboards
│   │   ├── services/         # Axios API client
│   │   ├── App.jsx           # Main app component & routes
│   │   └── main.jsx          # Entry point
│   ├── package.json
│   ├── vercel.json
│   └── vite.config.js
└── README.md
```
