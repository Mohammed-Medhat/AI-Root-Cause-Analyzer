# AI Root Cause Analyzer

**AI-Powered Root Cause Analyzer  |  Personal Project  |  Remote  |  2025**

- Built an end-to-end RAG pipeline using LangChain and ChromaDB to ingest and semantically retrieve incident records, powering automated root cause analysis with Gemini 2.5 Flash.
- Developed a FastAPI backend with a human-in-the-loop feedback mechanism and a real-time dark-mode dashboard UI for incident querying and analyst review.

---

## Overview

An autonomous root cause analysis engine powered by Retrieval-Augmented Generation (RAG). The system ingests historical incident records into a ChromaDB vector store, retrieves semantically relevant context via LangChain, and uses Gemini 2.5 Flash to generate structured root cause reports — complete with source citations and a human-in-the-loop feedback mechanism.

## Tech Stack

- **LLM**: Gemini 2.5 Flash (Google Generative AI)
- **RAG Framework**: LangChain + ChromaDB
- **Backend**: FastAPI
- **Frontend**: Static HTML/JS dashboard
- **Data**: Google SERP API for structured web queries

## Features

- 📥 Batch ingestion of incident data into ChromaDB vector store
- 🔍 Semantic retrieval with source citations
- 🤖 Gemini-powered root cause summarization
- 🔄 Human-in-the-loop feedback loop (`feedback.py`)
- 🌐 REST API via FastAPI (`server.py`)

## Getting Started

```bash
# Install dependencies
pip install -r requirements.txt

# Ingest incident data
python ingest.py

# Start the API server
python server.py
```

## Project Structure

```
AI-Root-Cause-Analyzer/
├── ingest.py          # Data ingestion into ChromaDB
├── rag_chain.py       # LangChain RAG pipeline
├── server.py          # FastAPI backend
├── feedback.py        # Human-in-the-loop feedback
├── main.py            # Entry point
├── static/            # Frontend dashboard
└── data/              # Incident records
```