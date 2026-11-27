from typing import List, Optional
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage
from pydantic import BaseModel, Field
from app.utils.ai_utils import generate_embedding, llm, analyze_ticket_chat_ai, generate_closure_summary, generate_soap_note, pinecone_index
from app.models import Report, Ticket, Patient, ChatMessage, MedicalDocumentChunk, MedicalDocumentParent
from beanie import PydanticObjectId
from beanie.operators import NotIn
from langgraph.types import interrupt
import asyncio
import os
import httpx
from langchain_core.runnables import RunnableConfig

@tool
async def search_medical_knowledge(query: str) -> str:
    """
    Searches the verified medical knowledge base for information to answer the user's query.
    Returns excerpts from medical documents (e.g. guidelines, PDFs) relevant to the query.
    `query` must describe the user's actual symptoms or medical question in their own terms. If the message
    is too vague to search (e.g. "I feel bad", "I have a problem"), ask the user what symptoms they have first.
    """
    try:
        embedding = await generate_embedding(query)

        if not pinecone_index:
            return "Vector database is not configured."
            
        query_response = pinecone_index.query(
            vector=embedding,
            top_k=3,
            include_metadata=True
        )
        
        results = query_response.get("matches", [])
        
        if not results:
            return "No matching medical knowledge found for this query."
        
        
        formatted_results = []
        parent_ids_fetched = set()
        for res in results:
            score = res.get("score", 0)
            if score >= 0.6:
                metadata = res.get("metadata", {})
                parent_id = metadata.get("parentId")
                if parent_id and str(parent_id) not in parent_ids_fetched:
                    parent_doc = await MedicalDocumentParent.get(PydanticObjectId(parent_id))
                    if parent_doc:
                        formatted_results.append(
                            f"--- Source: {parent_doc.title} ---\n{parent_doc.content}\n"
                        )
                        parent_ids_fetched.add(str(parent_id))
        
        if not formatted_results:
            return "No highly relevant medical knowledge found."
            
        return "\n".join(formatted_results)
        
    except Exception as e:
        return f"Error during medical knowledge retrieval: {str(e)}"

def _parse_ticket_id(ticket_id: str):
    try:
        return PydanticObjectId(ticket_id.strip())
    except Exception:
        return None


@tool
async def create_ticket(title: str, description: str, config: RunnableConfig) -> str:
    """
    Creates a support ticket for the patient. Use this tool if the user explicitly asks to create a support ticket, raise a complaint, or open a case for a specialist.
    Only call it once the user has described their actual issue. `title` must be a short, specific summary
    (e.g. "Persistent migraine for 3 days") and `description` must summarize the details the user gave.
    Never use generic placeholders like "Support Ticket"; if details are missing, ask the user first.
    """
    user_id = config.get("configurable", {}).get("user_id")
    if not user_id:
        return "Error: You must be logged in to create a ticket."
    if config.get("configurable", {}).get("user_role") != "patient":
        return "Only patient accounts can create support tickets."

    approval = interrupt({
        "action": "approve_ticket",
        "title": title,
        "description": description
    })
    

    if not approval or not approval.get("approved", False):
        return "Ticket creation cancelled by user."

    ticket = Ticket(
        title=title.strip(),
        description=description.strip(),
        created_by=PydanticObjectId(user_id),
        status="TODO"
    )
    await ticket.insert()
    
    from app.routers.tickets import process_ticket_ai
    asyncio.create_task(process_ticket_ai(str(ticket.id), title, description))
    
    return f"Ticket successfully created! Ticket ID: {ticket.id}."

@tool
async def list_tickets(config: RunnableConfig) -> str:
    """
    Lists the tickets created by the user. Use this tool if the user asks to see their tickets, list their open cases, or check status.
    """
    try:
        user_id = config.get("configurable", {}).get("user_id")
        user_role = config.get("configurable", {}).get("user_role")
        
        if not user_id:
            return "Error: You must be logged in to list tickets."

        if user_role == "doctor":
            tickets = await Ticket.find(Ticket.assigned_to == PydanticObjectId(user_id)).sort("-created_at").to_list()
            if not tickets:
                return "You have no tickets currently assigned to you."
            formatted = [
                "CRITICAL INSTRUCTION: You MUST show the following list to the user exactly as provided in your response. Do not summarize it. Preserve all markdown formatting.",
                "Here are the tickets currently assigned to you:"
            ]
            for t in tickets:
                formatted.append(f"- Ticket ID: {t.id} | Title: {t.title} | Status: {t.status} | Priority: {t.priority or 'N/A'}")
            return "\n".join(formatted)
        else:
            tickets = await Ticket.find(Ticket.created_by == PydanticObjectId(user_id)).sort("-created_at").to_list()
            if not tickets:
                return "You have not submitted any support tickets yet."
            formatted = [
                "CRITICAL INSTRUCTION: You MUST show the following list to the user exactly as provided in your response. Do not summarize it. Preserve all markdown formatting.",
                "Here are your submitted tickets:"
            ]
            for t in tickets:
                formatted.append(f"- Ticket ID: {t.id} | Title: {t.title} | Status: {t.status} | Specialist Required: {', '.join(t.specialist) if t.specialist else 'Triage Pending'}")
            return "\n".join(formatted)
            
    except Exception as e:
        return f"Error retrieving tickets: {str(e)}"

@tool
async def emergency(symptom: str) -> str:
    """
    Handles critical, life-threatening medical emergencies (e.g. chest pain, severe bleeding, breathing difficulties). Use this tool ONLY if the symptoms indicate high risk of urgent harm.
    Only use it for symptoms the user says they (or someone with them) have right now — not for general questions,
    past events, or hypotheticals (e.g. "what are the signs of a heart attack?"). `symptom` must be the symptom the
    user described, in their words.
    """
    return (
        f"🚨 EMERGENCY WARNING: The symptom '{symptom}' you described indicates a potential medical emergency.\n\n"
        "Please follow these instructions immediately:\n"
        "1. CALL 911 (or your local emergency number) immediately.\n"
        "2. Do NOT attempt to drive yourself to the hospital; wait for an ambulance.\n"
        "3. Remain calm, sit or lie down, and stay in a safe environment.\n"
        "4. If you are with someone, notify them of your symptoms immediately."
    )



class GradeDocuments(BaseModel):
    """Binary score for relevance check on retrieved documents."""
    binary_score: str = Field(description="Documents are relevant to the question, 'yes' or 'no'")

class GradeHallucinations(BaseModel):
    """Binary score for hallucination check on generated answer."""
    binary_score: str = Field(description="Answer is grounded in the facts, 'yes' or 'no'")

class GradeAnswer(BaseModel):
    """Binary score to assess if answer addresses question."""
    binary_score: str = Field(description="Answer addresses the question, 'yes', 'fallback', or 'rewrite'")

@tool
async def check_relevance(query: str, documents: str) -> str:
    """Checks if the retrieved documents are relevant to the user's query."""
    system = """You are a grader assessing relevance of a retrieved document to a user question. \n 
    If the document contains medical information related to the user's symptoms or question, grade it as relevant. \n
    It does not need to be a perfect match, just relevant enough to help form an answer. \n
    Give a binary score 'yes' or 'no' score to indicate whether the document is relevant to the question."""
    
    grader_llm = llm.with_structured_output(GradeDocuments)
    grade = await grader_llm.ainvoke([
        SystemMessage(content=system), 
        HumanMessage(content=f"Question: {query} \n\n Document: {documents}")
    ])
    return grade.binary_score

@tool
async def check_support(documents: str, generation: str) -> str:
    """Checks if a drafted answer is strictly grounded in the retrieved documents (hallucination check)."""
    system = """You are a grader assessing whether an LLM generation is grounded in / supported by a set of retrieved documents. \n 
    Medical accuracy is critical. If the answer contains information NOT present in the provided documents (hallucinations), grade it as 'no'.
    Give a binary score 'yes' or 'no'. 'yes' means that the answer is strictly grounded in / supported by the set of documents."""
    
    grader_llm = llm.with_structured_output(GradeHallucinations)
    grade = await grader_llm.ainvoke([
        SystemMessage(content=system),
        HumanMessage(content=f"Set of documents: \n\n {documents} \n\n LLM generation: {generation}")
    ])
    return grade.binary_score

@tool
async def check_usefulness(query: str, generation: str) -> str:
    """Checks if the drafted answer addresses and resolves the user's query."""
    system = """You are a medical grader assessing whether an answer addresses / resolves a user question. \n 
    - 'yes': The answer resolves the question accurately and safely.
    - 'rewrite': The answer is partially relevant but lacks critical detail that might be found with a better search query.
    - 'fallback': The answer does not resolve the question and further searching our records is unlikely to help (e.g. out-of-scope medical question).
    """
    
    grader_llm = llm.with_structured_output(GradeAnswer)
    grade = await grader_llm.ainvoke([
        SystemMessage(content=system),
        HumanMessage(content=f"User question: \n\n {query} \n\n LLM generation: {generation}")
    ])
    return grade.binary_score

async def _search_facilities_tavily(location: str, facility_type: str, api_key: str) -> Optional[str]:
    """Queries Tavily Search API for nearby medical facilities."""
    url = "https://api.tavily.com/search"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "query": f"nearest {facility_type} in {location} address phone",
        "search_depth": "basic",
        "include_answer": True,
        "max_results": 5,
    }

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    answer = (data.get("answer") or "").strip()
    results = data.get("results") or []
    if not answer and not results:
        return None

    formatted = [
        "CRITICAL INSTRUCTION: You MUST show the facility names and details below to the user in your response. Do not omit them or replace them with a generic disclaimer.",
        f"Here are {facility_type}s near {location}:\n",
    ]
    if answer:
        formatted.append(f"Summary:\n{answer}\n")

    for item in results[:5]:
        title = (item.get("title") or "Unknown Facility").strip()
        snippet = (item.get("content") or "").strip()
        entry = f"🏥 {title}"
        if snippet:
            entry += f"\nℹ️ {snippet}"
        formatted.append(entry + "\n")

    return "\n".join(formatted)


async def _search_facilities_nominatim(location: str, facility_type: str) -> Optional[str]:
    """Fallback geocoder search via OpenStreetMap Nominatim."""
    url = "https://nominatim.openstreetmap.org/search"
    params = {
        "q": f"{facility_type} near {location}",
        "format": "json",
        "limit": 3,
    }
    headers = {"User-Agent": "AI-Medical-Triage-Hub/1.0"}

    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(url, params=params, headers=headers)
        response.raise_for_status()
        results = response.json()

    if not results:
        return None

    formatted = [
        "CRITICAL INSTRUCTION: You MUST show the following list to the user exactly as provided in your response. Do not summarize it. Preserve all markdown formatting.",
        f"Here are the nearest {facility_type}s near {location}:\n\n",
    ]
    for place in results:
        name = place.get("name", "Unknown Facility")
        address = place.get("display_name", "Unknown Address")
        if address.startswith(name + ", "):
            address = address[len(name) + 2:]
        formatted.append(f"🏥 {name}\n📍 {address}\n")

    return "\n".join(formatted)


@tool
async def find_nearby_facility(location: str, facility_type: str = "hospital") -> str:
    """
    Finds the nearest medical facility based on a location string.
    `location` must be a place the user actually stated (city, area, or address). If the user has not
    said where they are, do not guess — ask them for their city or area first. Never pass placeholders like
    "near me", "here", or "user location".
    `facility_type` is the kind of place the user asked for (e.g. "hospital", "clinic", "pharmacy"); use
    "hospital" if they did not say.
    """
    tavily_api_key = (os.getenv("TAVILY_API_KEY") or "").strip()
    if tavily_api_key:
        try:
            tavily_result = await _search_facilities_tavily(location, facility_type, tavily_api_key)
            if tavily_result:
                return tavily_result
        except Exception as e:
            print(f"Warning: Tavily facility search failed, falling back to Nominatim: {e}")

    try:
        nominatim_result = await _search_facilities_nominatim(location, facility_type)
        if nominatim_result:
            return nominatim_result
        return f"I couldn't find any {facility_type}s near '{location}'."
    except Exception as e:
        return f"Error finding nearby facilities: {str(e)}"

tools = [search_medical_knowledge, create_ticket, list_tickets, emergency, find_nearby_facility]

async def _close_ticket_record(ticket: Ticket) -> str:
    """Closes the given ticket in place and returns the AI-generated closure summary."""
    chat_history_text = ""
    if ticket.channel_id:
        messages = await ChatMessage.find(ChatMessage.ticket_id == PydanticObjectId(ticket.id)).sort("created_at").limit(50).to_list()
        chat_history_text = "\\n".join([f"{m.sender_name}: {m.text}" for m in messages])

    context = (ticket.helpful_notes or "") + "\\n\\nChat History:\\n" + chat_history_text
    summary = await generate_closure_summary(ticket.title, ticket.description, context)

    ticket.status = "completed"
    if ticket.helpful_notes:
        ticket.helpful_notes += f"\\n\\n[CLOSURE]: {summary}"
    else:
        ticket.helpful_notes = f"[CLOSURE]: {summary}"

    await ticket.save()
    return summary


async def _generate_report_record(ticket: Ticket, user_id: str) -> None:
    """Generates and saves a SOAP note report for an already-closed ticket."""
    chat_transcript = ""
    if ticket.channel_id:
        messages = await ChatMessage.find(ChatMessage.ticket_id == PydanticObjectId(ticket.id)).sort("created_at").limit(100).to_list()
        chat_transcript = "\\n".join([f"{m.sender_name}: {m.text}" for m in messages])

    content = await generate_soap_note(ticket.title, ticket.description, chat_transcript)
    if not content:
        content = {
            "subjective": f"Complaint: {ticket.title}\\n{ticket.description}",
            "objective": "None reported",
            "assessment": "Pending AI analysis",
            "plan": "Follow up required"
        }

    formatted_report = f"**SUBJECTIVE**: {content.get('subjective', '')}\\n**OBJECTIVE**: {content.get('objective', '')}\\n**ASSESSMENT**: {content.get('assessment', '')}\\n**PLAN**: {content.get('plan', '')}"

    content['ticket_id'] = str(ticket.id)
    content['doctor_id'] = str(user_id)

    report = Report(
        content=content,
        formatted_report=formatted_report,
        ticket_id=str(ticket.id)
    )
    await report.insert()

    ticket.status = "Report Sent"
    await ticket.save()


@tool
async def analyze_closable_tickets(config: RunnableConfig) -> str:
    """
    Analyzes tickets assigned to the doctor that are NOT already closed (excludes "completed" and "Report Sent"),
    identifies which of those still-open tickets are recommended for closure, then pauses and asks the doctor
    to explicitly pick which of the recommended tickets to close via a human-in-the-loop approval UI.
    Only the tickets the doctor selects are closed (and get a report generated) — nothing is closed automatically.
    Use this tool when the doctor asks to find tickets that can be closed, or to close closable tickets.
    """
    user_id = config.get("configurable", {}).get("user_id")
    if not user_id:
        return "Error: You must be logged in as a doctor to use this tool."

    try:
        tickets = await Ticket.find(
            Ticket.assigned_to == PydanticObjectId(user_id),
            NotIn(Ticket.status, ["completed", "Report Sent"])
        ).to_list()

        if not tickets:
            return "You have no open tickets."

        closable_tickets = []
        for ticket in tickets:
            if not ticket.channel_id:
                continue
            messages = await ChatMessage.find(ChatMessage.ticket_id == PydanticObjectId(ticket.id)).sort("created_at").limit(50).to_list()
            if not messages:
                continue

            formatted_messages = [{"user": {"name": m.sender_name}, "text": m.text} for m in messages]
            analysis = await analyze_ticket_chat_ai(formatted_messages)

            recommended_status = (analysis.get("recommendedStatus") or "").strip().lower() if analysis else ""
            if analysis and recommended_status != "in_progress":
                closable_tickets.append({
                    "id": str(ticket.id),
                    "title": ticket.title,
                    "reasoning": analysis.get("reasoning", "AI suggests closure based on chat history.")
                })

        if not closable_tickets:
            return "No tickets are currently recommended for closure based on AI analysis of the chat history."
    except Exception as e:
        return f"Error analyzing tickets: {str(e)}"

    approval = interrupt({
        "action": "approve_ticket_closures",
        "candidates": closable_tickets
    })

    if not approval or not approval.get("approved", False):
        return "Ticket closure cancelled by doctor. No tickets were closed."

    selected_ids = approval.get("selected_ids") or []
    candidate_ids = {t["id"] for t in closable_tickets}
    valid_selected_ids = [sid for sid in selected_ids if sid in candidate_ids]

    if not valid_selected_ids:
        return "No tickets were selected for closure. No tickets were closed."

    closed_results = []
    for ticket_id in valid_selected_ids:
        try:
            ticket = await Ticket.get(ticket_id)
            if not ticket or str(ticket.assigned_to) != user_id:
                closed_results.append(f"- Ticket {ticket_id}: Error, not found or not authorized.")
                continue

            await _close_ticket_record(ticket)
            await _generate_report_record(ticket, user_id)
            closed_results.append(f"- Ticket {ticket_id} ({ticket.title}): Closed and report sent.")
        except Exception as e:
            closed_results.append(f"- Ticket {ticket_id}: Error closing ticket - {str(e)}")

    formatted = [
        "CRITICAL INSTRUCTION: Show this summary exactly as provided.",
        f"Closed {len(valid_selected_ids)} ticket(s) as confirmed by the doctor:"
    ]
    formatted.extend(closed_results)
    return "\n".join(formatted)

@tool
async def analyze_reportable_tickets(config: RunnableConfig) -> str:
    """
    Lists tickets assigned to the doctor that are already closed ("completed") but do NOT yet have a
    report generated (report generation moves a ticket to "Report Sent"). Then pauses and asks the doctor
    to explicitly pick which of these closed-but-unreported tickets should have a report generated, via a
    human-in-the-loop approval UI. Only the tickets the doctor selects get a report generated — nothing is
    generated automatically. Use this when the doctor asks to find closed tickets without a report, or to
    generate reports for closed tickets.
    """
    user_id = config.get("configurable", {}).get("user_id")
    if not user_id:
        return "Error: You must be logged in as a doctor to use this tool."

    try:
        tickets = await Ticket.find(
            Ticket.assigned_to == PydanticObjectId(user_id),
            Ticket.status == "completed"
        ).to_list()

        if not tickets:
            return "You have no closed tickets awaiting a report."

        candidates = [
            {
                "id": str(ticket.id),
                "title": ticket.title,
                "reasoning": "Closed, no report generated yet."
            }
            for ticket in tickets
        ]
    except Exception as e:
        return f"Error listing reportable tickets: {str(e)}"

    approval = interrupt({
        "action": "approve_report_generation",
        "candidates": candidates
    })

    if not approval or not approval.get("approved", False):
        return "Report generation cancelled by doctor. No reports were generated."

    selected_ids = approval.get("selected_ids") or []
    candidate_ids = {c["id"] for c in candidates}
    valid_selected_ids = [sid for sid in selected_ids if sid in candidate_ids]

    if not valid_selected_ids:
        return "No tickets were selected for report generation. No reports were generated."

    report_results = []
    for ticket_id in valid_selected_ids:
        try:
            ticket = await Ticket.get(ticket_id)
            if not ticket or str(ticket.assigned_to) != user_id:
                report_results.append(f"- Ticket {ticket_id}: Error, not found or not authorized.")
                continue
            if ticket.status != "completed":
                report_results.append(f"- Ticket {ticket_id}: Skipped, no longer awaiting a report.")
                continue

            await _generate_report_record(ticket, user_id)
            report_results.append(f"- Ticket {ticket_id} ({ticket.title}): Report generated and sent.")
        except Exception as e:
            report_results.append(f"- Ticket {ticket_id}: Error generating report - {str(e)}")

    formatted = [
        "CRITICAL INSTRUCTION: Show this summary exactly as provided.",
        f"Generated reports for {len(valid_selected_ids)} ticket(s) as confirmed by the doctor:"
    ]
    formatted.extend(report_results)
    return "\n".join(formatted)

@tool
async def close_ticket(ticket_id: str, config: RunnableConfig) -> str:
    """
    Closes a specific ticket (by ID, as explicitly requested by the doctor) and adds an AI-generated summary
    to the helpful notes. Use this only for a single ticket the doctor has directly named, not for bulk closure
    (use analyze_closable_tickets for bulk closure, which handles doctor confirmation itself).
    `ticket_id` must be the exact ticket ID (a Mongo ObjectId) given by the doctor or shown by list_tickets —
    never a title and never a guessed ID. This acts immediately with no approval step: if the doctor has not
    said which ticket, or their description matches more than one, call list_tickets and ask which one first.
    """
    try:
        user_id = config.get("configurable", {}).get("user_id")
        object_id = _parse_ticket_id(ticket_id)
        ticket = await Ticket.get(object_id) if object_id else None
        if not ticket:
            return f"Ticket {ticket_id} not found. Double check the ticket ID (call list_tickets if you're not sure of it)."

        if str(ticket.assigned_to) != user_id:
            return f"You are not authorized to close Ticket {ticket_id} - it is not assigned to you."

        if ticket.status in ("completed", "Report Sent"):
            return f"Ticket {ticket_id} is already closed (status: {ticket.status}). No action was taken."

        await _close_ticket_record(ticket)
        return f"Ticket {ticket_id} successfully closed. Summary added."

    except Exception as e:
        return f"Error closing ticket {ticket_id}: {str(e)}"

@tool
async def generate_report(ticket_id: str, config: RunnableConfig) -> str:
    """
    Generates a SOAP note report for a specific ticket (by ID, as explicitly requested by the doctor) and
    sends it to the admin. Use this only for a single ticket the doctor has directly named, not for bulk
    report generation (use analyze_reportable_tickets for bulk, which handles doctor confirmation itself).
    `ticket_id` must be the exact ticket ID (a Mongo ObjectId) given by the doctor or shown by list_tickets —
    never a title and never a guessed ID. This acts immediately with no approval step: if the doctor has not
    said which ticket, or their description matches more than one, call list_tickets and ask which one first.
    The ticket must already be closed; if it isn't, tell the doctor rather than closing it yourself.
    """
    try:
        user_id = config.get("configurable", {}).get("user_id")
        object_id = _parse_ticket_id(ticket_id)
        ticket = await Ticket.get(object_id) if object_id else None
        if not ticket:
            return f"Ticket {ticket_id} not found. Double check the ticket ID (call list_tickets if you're not sure of it)."

        if str(ticket.assigned_to) != user_id:
            return f"You are not authorized to generate a report for Ticket {ticket_id} - it is not assigned to you."

        if ticket.status == "Report Sent":
            return f"Ticket {ticket_id} already has a report generated. No action was taken."

        if ticket.status != "completed":
            return f"Ticket {ticket_id} must be closed before generating a report (current status: {ticket.status})."

        await _generate_report_record(ticket, user_id)

        return f"Report generated and sent for ticket {ticket_id} successfully."

    except Exception as e:
        return f"Error generating report for ticket {ticket_id}: {str(e)}"