import os
import json
import httpx
import sys
from typing import Optional
from fastmcp import FastMCP
import uvicorn

# 1. Initialize MCP Server
mcp = FastMCP("USPTO_Patent_Search")
#app = mcp.http_app(path="/mcp")


# Configuration via Environment Variables (formerly Valves)
USPTO_API_KEY = os.getenv("USPTO_API_KEY")
MODE = os.getenv("MCP_TRANSPORT", "stdio").lower()
BASE_URL = "https://api.uspto.gov/api/v1/patent"
DOWNLOAD_DIR = os.path.join(os.getcwd(), "downloads")


# Ensure download directory exists
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def _get_headers():
    if not USPTO_API_KEY:
        raise ValueError("USPTO_API_KEY environment variable is missing.")
    return {
        "X-API-KEY": USPTO_API_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


# --- TOOL 1: SEARCH PATENTS ---
@mcp.tool()
async def search_patents(
    inventor: Optional[str] = None,
    applicant: Optional[str] = None,
    attorney: Optional[str] = None,
    attorney_id: Optional[str] = None,
    law_firm: Optional[str] = None,
    address: Optional[str] = None,
    phone: Optional[str] = None,
    title: Optional[str] = None,
    keywords: Optional[str] = None,
    patent_type: Optional[str] = "Utility",
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> str:
    """
    Search for US Patents using the USPTO API.
    Returns a JSON string of results including Application ID, Patent Number, Title, and Dates.
    """
    try:
        query_parts = []

        def format_val(value):
            if value and " " in value and not value.startswith('"') and "*" not in value:
                return f'"{value}"'
            return value

        # --- Filter Logic (Ported from Source [3-5]) ---
        if inventor:
            query_parts.append(f"applicationMetaData.inventorBag.inventorNameText:{format_val(inventor)}")
        if applicant:
            query_parts.append(f"applicationMetaData.firstApplicantName:{format_val(applicant)}")
        if attorney:
            parts = attorney.split()
            if len(parts) >= 2:
                query_parts.append(f"recordAttorney.attorneyBag.firstName:{format_val(parts[0])}")
                query_parts.append(f"recordAttorney.attorneyBag.lastName:{format_val(parts[-1])}")
            else:
                query_parts.append(f"recordAttorney.attorneyBag.nameText:{format_val(attorney)}")
        if attorney_id:
            query_parts.append(f"recordAttorney.attorneyBag.registrationNumber:{attorney_id}")
        if law_firm:
            val = format_val(law_firm)
            query_parts.append(f"(applicationMetaData.correspondenceAddressBag.nameLineOneText:{val} OR recordAttorney.attorneyBag.nameLineOneText:{val})")
        if address:
            query_parts.append(f"applicationMetaData.correspondenceAddressBag.addressLineOneText:{format_val(address)}")
        if phone:
            query_parts.append(f"applicationMetaData.correspondenceAddressBag.phoneNumber:{phone}")
        if title:
            query_parts.append(f"inventionTitle:{format_val(title)}")
        if patent_type:
            query_parts.append(f"applicationMetaData.applicationTypeLabelName:{patent_type}")
        if keywords:
            query_parts.append(keywords)

        full_query = " AND ".join(query_parts) if query_parts else "*"

        # --- Payload Construction ---
        payload = {
            "q": full_query,
            "pagination": {"offset": 0, "limit": 20},
            "fields": [
                "applicationNumberText", 
                "patentNumber", 
                "inventionTitle",
                "applicationMetaData.patentNumber", 
                "applicationMetaData.inventionTitle",
                "applicationMetaData.filingDate", 
                "applicationMetaData.grantDate",
                "applicationMetaData.firstApplicantName",
                "applicationMetaData.inventorBag"  # <--- CRITICAL FIX: Requesting Inventor Data
            ],
        }

        if status:
            payload["filters"] = [{"name": "applicationMetaData.applicationStatusDescriptionText", "value": [status]}]
        
        if date_from and date_to:
            payload["rangeFilters"] = [{"field": "applicationMetaData.grantDate", "valueFrom": date_from, "valueTo": date_to}]

        # --- Async Request via HTTPX ---
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BASE_URL}/applications/search",
                headers=_get_headers(),
                json=payload,
                timeout=20.0
            )

            if response.status_code != 200:
                return f"API Error {response.status_code}: {response.text}"
            
            data = response.json()
            raw_results = data.get("patentFileWrapperDataBag", [])

            if not raw_results:
                return "No patents found."

            # --- Formatting (Ported from Source [6]) ---
            clean_results = []
            for item in raw_results:
                meta = item.get("applicationMetaData", {})
                
                # --- CRITICAL FIX: Parsing the Inventor Bag ---
                # The API returns this as either a list (multiple inventors) or a dict (single inventor)
                inventors = []
                bag = meta.get("inventorBag", [])
                
                if isinstance(bag, list):
                    for inv in bag:
                        name = inv.get("inventorNameText", "")
                        if name: inventors.append(name)
                elif isinstance(bag, dict):
                    inventors.append(bag.get("inventorNameText", ""))
                
                inventor_str = ", ".join(inventors) if inventors else "Unknown"

                clean_results.append({
                    "Application ID": item.get("applicationNumberText", "Unknown"),
                    "Patent Number": item.get("patentNumber") or meta.get("patentNumber") or "Pending",
                    "Title": item.get("inventionTitle") or meta.get("inventionTitle") or "No Title",
                    "Inventor": inventor_str,  # <--- Now the LLM can see this!
                    "Filing Date": meta.get("filingDate", "N/A"),
                    "Grant Date": meta.get("grantDate", "N/A"),
                    "Applicant": meta.get("firstApplicantName", "N/A"),
                })

            return json.dumps(clean_results)

    except Exception as e:
        return f"Error: {str(e)}"

# --- TOOL 2: LIST FILES ---
@mcp.tool()
async def get_patent_file_links(application_number: str, filter_text: Optional[str] = None) -> str:
    """
    List documents for a specific Application Number.
    Supports filtering by text (e.g. 'claims', 'remarks').
    """
    try:
        app_id = application_number.strip()
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{BASE_URL}/applications/{app_id}/documents",
                headers=_get_headers(),
                timeout=30.0
            )

            if response.status_code != 200:
                return f"API Error {response.status_code}: {response.text}"

            docs = response.json().get("documentBag", [])
            if not docs:
                return "No documents found."

            all_docs = []
            for doc in docs:
                desc = doc.get("documentCodeDescriptionText", "Unknown")
                date = doc.get("officialDate", "")[:10]
                for option in doc.get("downloadOptionBag", []):
                    if option.get("downloadUrl"):
                        all_docs.append({
                            "Date": date,
                            "Description": desc,
                            "Format": option.get("mimeTypeIdentifier", "FILE"),
                            "Link": option.get("downloadUrl"),
                        })

            all_docs.sort(key=lambda x: x["Date"], reverse=True)

            filtered_docs = []
            if filter_text:
                search_term = filter_text.lower()
                for doc in all_docs:
                    if search_term in doc["Description"].lower():
                        filtered_docs.append(doc)
            else:
                filtered_docs = all_docs

            # Safety limit (Ported from Source [7])
            final_output = filtered_docs[:50] if len(filtered_docs) > 50 else filtered_docs
            result_note = f"Displaying {len(final_output)} matches."

            return json.dumps({"Application": app_id, "Note": result_note, "Documents": final_output})

    except Exception as e:
        return f"Error: {str(e)}"

# --- TOOL 3: SAVE FILE ---
@mcp.tool()
async def save_file(url: str, name: str) -> str:
    """
    Download a file from a USPTO URL and save it to the local 'downloads' folder.
    """
    try:
        safe_name = os.path.basename(name)
        if not safe_name.lower().endswith(".pdf"):
            safe_name += ".pdf"

        save_path = os.path.join(DOWNLOAD_DIR, safe_name)

        async with httpx.AsyncClient() as client:
            async with client.stream("GET", url, headers=_get_headers(), timeout=60.0) as response:
                if response.status_code != 200:
                    return f"Download Failed. Status: {response.status_code}"
                
                with open(save_path, "wb") as f:
                    async for chunk in response.aiter_bytes():
                        f.write(chunk)
        
        return f"SUCCESS: Saved '{safe_name}' to {save_path}"

    except Exception as e:
        return f"System Error: {str(e)}"

if __name__ == "__main__":
    #mcp.run(transport="http", host="127.0.0.1", port=8001)
    if MODE == "stdio":
        # MCP SDK stdio (what mcpo likes)
        mcp.run()
    elif MODE == "sse":
        # for fastmcp-style server expose SSE on /mcp or /sse depending how you built app
        # (you said /mcp expects text/event-stream, so keep /mcp)
        mcp.run(transport="sse", host="0.0.0.0", port=8001)
    elif MODE in ("http", "streamable-http"):
        mcp.run(transport="http", host="0.0.0.0", port=8001)
    else:
        raise ValueError(f"Unknown MCP_TRANSPORT={MODE}")
		
		
