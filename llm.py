import base64, mimetypes, os
from typing import Literal, Optional
from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings

class Reply(BaseModel):
    transcript: str = Field(description="What the customer said, verbatim")
    intent: Literal["details", "cancel", "not_home", "do_not_call", "question", "other"]
    problem: Optional[str] = Field(None, description="Appliance problem, in English")
    landmark: Optional[str] = None
    slot: Optional[Literal["09-11", "11-13", "14-16", "16-18"]] = None
    slot_vague: bool = Field(False, description="A time was mentioned but is not one definite slot")
    other_day: bool = Field(False, description="Wants a day other than tomorrow")
    urgent: bool = Field(False, description="Safety risk: burning smell, smoke, sparks, shock, gas leak")

class Answer(BaseModel):
    found: bool
    answer: str

EXTRACT = """Extract structured data from a repair-visit customer's reply (Hindi, English or mixed).
Slots are 24h windows: 09-11, 11-13, 14-16, 16-18. Never guess: vague times such as 'after lunch'
or 'maybe' give slot=null and slot_vague=true. Leave unknown fields null.
slot is the time the customer wants, never a time they say they cannot do.
Use intent=cancel only when they ask to cancel this visit; asking about cancellation is a question."""

RAG = """Answer only from the context. Set found=false if the context does not answer the exact question.
The cost of a particular repair is unknown until inspection: a visit charge or service price does not answer it.

Context:
{context}"""

def model():
    return ChatGoogleGenerativeAI(model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash-lite"), max_retries=2, timeout=90)

def extract(reply: str) -> Reply:
    """reply is typed text, or the path of an audio file."""
    content = reply
    if reply.endswith((".wav", ".mp3", ".m4a")):
        data = base64.b64encode(open(reply, "rb").read()).decode()
        content = [{"type": "media", "mime_type": mimetypes.guess_type(reply)[0] or "audio/mp4", "data": data}]
    return model().with_structured_output(Reply).invoke([SystemMessage(EXTRACT), HumanMessage(content)])

_store = None
def answer(question: str) -> Answer:
    global _store
    if _store is None:
        embeddings = GoogleGenerativeAIEmbeddings(model=os.getenv("EMBED_MODEL", "gemini-embedding-001"))
        _store = InMemoryVectorStore.from_texts(open("data/faq.md").read().split("\n\n"), embeddings)
    context = "\n\n".join(d.page_content for d in _store.similarity_search(question, k=3))
    return model().with_structured_output(Answer).invoke([SystemMessage(RAG.format(context=context)), HumanMessage(question)])
