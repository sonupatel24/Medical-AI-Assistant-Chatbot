from flask import Flask, render_template, request, jsonify
from research.trials import (
    extract_text_from_url,
    search_medical_sources,
    validate_url
)
import google.generativeai as genai
from dotenv import load_dotenv
import os
import traceback
import logging
import json
from datetime import datetime
from werkzeug.utils import secure_filename
import uuid
from dbchatbot import db_manager
import tempfile
import asyncio
from playwright.async_api import async_playwright
import requests
from bs4 import BeautifulSoup
from flask import send_from_directory

app = Flask(__name__)

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
# Load environment variables
load_dotenv()

GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
genai.configure(api_key=GOOGLE_API_KEY)

# File upload configuration
UPLOAD_FOLDER = 'temp_uploads'
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {
    'pdf', 'txt', 'docx', 'doc', 'xlsx', 'xls',
    'png', 'jpg', 'jpeg', 'gif', 'bmp', 'tiff'
}
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# Set max content length for file uploads (50MB for voice files)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024


def allowed_file(filename):
    """Check if file extension is allowed"""
    return '.' in filename and \
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_mime_type(filename):
    """Get MIME type based on file extension"""
    ext = filename.rsplit('.', 1)[1].lower()
    mime_types = {
        'pdf': 'application/pdf',
        'txt': 'text/plain',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'doc': 'application/msword',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'xls': 'application/vnd.ms-excel',
        'png': 'image/png',
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'gif': 'image/gif',
        'bmp': 'image/bmp',
        'tiff': 'image/tiff'
    }
    return mime_types.get(ext, 'application/octet-stream')


def gemini_report_analysis(file_path, user_question=""):
    """
    Analyze file using Gemini AI
    """
    try:
        # Upload file to Gemini
        uploaded_file = genai.upload_file(path=file_path)

        # Wait for processing
        import time
        while uploaded_file.state.name == "PROCESSING":
            time.sleep(2)
            uploaded_file = genai.get_file(uploaded_file.name)

        if uploaded_file.state.name == "FAILED":
            return " File processing failed. Please try again."
        previous_chats = db_manager.get_last_two_chats()
        # Create prompt based on whether user asked a question
        if user_question and user_question.strip():
            # User asked a specific question
            prompt = f"""
            You are a friendly AI Medical Assistant. Based on the uploaded file, answer the user's specific question in a clear and helpful manner.
            
            User Question: {user_question}
            
            chat_context: {previous_chats}

            INSTRUCTION ON CONTEXT USAGE:
            - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
            - Do not ask the patient to repeat details already mentioned in chat_context.
            - If the context is incomplete, ask clarifying questions before giving recommendations.
            - Only give advice that aligns with both the current question and the past conversation.
            
            RESPONSE FORMAT:
            - Start with a friendly 1-2 line introduction
            - Answer in 4-5 bullet points using HTML tags
            - Use <ul>, <li>, <strong>, and <p> tags
            - Keep language simple and in layman's terms
            - Be supportive and human-like in tone
            - If the file doesn't contain relevant information, mention this politely
            - If file contain information not related to medical, return "<p>I am medical chatbot please upload medical related file like lab test , reports , prescriptions</p>"

            IMPORTANT: If the file content doesn't relate to the user's question, respond with:
            "<p>I couldn't find information related to your specific question in this file. The file contains different information.</p>"

            STYLE & TONE:
            - Be calm, supportive, and friendly
            - Use simple, easy-to-understand language
            - Make it conversational and helpful
            """
        else:
            # No specific question - summarize the file
            user_question="Summarize the content written in this url"
            prompt = f"""
            You are a friendly AI Medical Assistant. Please analyze and summarize the content of this uploaded file.
            
            chat_context: {previous_chats}

            INSTRUCTION ON CONTEXT USAGE:
            - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
            - Do not ask the patient to repeat details already mentioned in chat_context.
            - If the context is incomplete, ask clarifying questions before giving recommendations.
            - Only give advice that aligns with both the current question and the past conversation.
            
            RESPONSE FORMAT:
            - Start with a friendly 1-2 line introduction about what the file contains
            - Summarize in 4-5 key bullet points using HTML tags
            - Use <ul>, <li>, <strong>, and <p> tags
            - Focus on the main points and important information
            - Keep language simple and in layman's terms
            - Be supportive and human-like in tone
            - If file contain information not related to medical, return "<p>I am medical chatbot please upload medical related file like lab test , reports , prescriptions</p>"


            STYLE & TONE:
            - Be calm, supportive, and friendly
            - Use simple, easy-to-understand language
            - Make it conversational and helpful
            - Focus on key insights and important information
            """

        # Generate response
        model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            system_instruction=prompt
        )

        response = model.generate_content([uploaded_file, prompt])
        
        # Clean up uploaded file from Gemini
        genai.delete_file(uploaded_file.name)
        db_manager.insert_chat(user_question.strip(), response.text)
        return response.text

    except Exception as e:
        logger.error(f"Error in gemini_report_analysis: {e}")
        return f" Error analyzing file: {str(e)}"


@app.route('/upload_file', methods=['POST'])
def upload_file():
    """
    Handle file uploads and analyze them
    """
    try:
        # Check if files are present in the request
        if 'files' not in request.files:
            return jsonify({
                'success': False,
                'error': 'No files provided'
            }), 400

        files = request.files.getlist('files')
        user_question = request.form.get('question', '').strip()

        # Check if files are selected
        if not files or files[0].filename == '':
            return jsonify({
                'success': False,
                'error': 'No files selected'
            }), 400

        results = []

        for file in files:
            # Check file size
            file.seek(0, os.SEEK_END)
            file_size = file.tell()
            file.seek(0)  # Reset file pointer

            if file_size > MAX_FILE_SIZE:
                return jsonify({
                    'success': False,
                    'error': f'File "{file.filename}" exceeds 10MB limit. Please upload smaller files.'
                }), 400

            # Check file extension
            if not allowed_file(file.filename):
                return jsonify({
                    'success': False,
                    'error': f'Unsupported file type: "{file.filename}". Supported: PDF, Word, Excel, Text files, and Images.'
                }), 400

            # Save file temporarily
            filename = secure_filename(file.filename)
            temp_file_path = os.path.join(UPLOAD_FOLDER, f"temp_{filename}")
            file.save(temp_file_path)

            try:
                # Analyze file with Gemini
                analysis_result = gemini_report_analysis(temp_file_path, user_question)

                results.append({
                    'filename': filename,
                    'analysis': analysis_result,
                    'file_size': f"{file_size / (1024 * 1024):.2f} MB"
                })

            except Exception as e:
                logger.error(f"Error processing file {filename}: {e}")
                results.append({
                    'filename': filename,
                    'analysis': f" Error processing file: {str(e)}",
                    'file_size': f"{file_size / (1024 * 1024):.2f} MB"
                })

            finally:
                # Clean up temporary file
                if os.path.exists(temp_file_path):
                    os.remove(temp_file_path)

        return jsonify({
            'success': True,
            'results': results,
            'has_question': bool(user_question),
            'question': user_question,
            'timestamp': datetime.now().isoformat()
        }), 200

    except Exception as e:
        logger.error(f"Error in upload_file: {e}")
        return jsonify({
            'success': False,
            'error': f'Server error: {str(e)}'
        }), 500


async def scrape_google_local(query):
    search_url = f"https://www.google.com/search?q={query}&tbm=lcl"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(search_url, timeout=60000)

        # wait for results to load
        await page.wait_for_selector(".VkpGBb", timeout=15000)

        # get page content after JS execution
        html = await page.content()
        await browser.close()

        soup = BeautifulSoup(html, "html.parser")

        results = []
        for item in soup.select(".VkpGBb")[:10]:
            name = item.select_one(".dbg0pd").get_text(strip=True) if item.select_one(".dbg0pd") else "N/A"
            rating = item.select_one(".BTtC6e").get_text(strip=True) if item.select_one(".BTtC6e") else "N/A"
            address = item.select_one(".rllt__details").get_text(" ", strip=True) if item.select_one(
                ".rllt__details") else "N/A"

            results.append({
                "name": name,
                "rating": rating,
                "address": address
            })
        return results


def scrape_justdial(query: str, city: str):
    url = f"https://www.justdial.com/{city}/{query.replace(' ', '-')}"
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers)
    soup = BeautifulSoup(resp.text, "html.parser")

    results = []
    for item in soup.select(".resultbox")[:10]:
        name = item.select_one(".resultbox_title")
        rating = item.select_one(".resultbox_totalrate")
        address = item.select_one(".resultbox_title_anchorbox")

        results.append({
            "name": name.text.strip() if name else "N/A",
            "rating": rating.text.strip() if rating else "N/A",
            "address": address.text.strip() if address else "N/A",
            "phone": "N/A"  # JustDial often hides phone without JS
        })
    return results


async def generate_response_with_gemini(prompt: str, web_content: str = "", source_url: str = "") -> str:
    """
    Generate response using Gemini AI
    """
    try:
        previous_chats = db_manager.get_last_two_chats()
        if web_content and source_url:
            # Check if user asked a specific question
            if prompt and prompt.strip() != "":
                # User asked a question - answer based on web content
                full_prompt = f"""
                            You are a friendly AI Assistant. Based on the following web content, answer the user's question in bullet points and keep it short.

                            IMPORTANT: If the web content doesn't have information related to the user's question, respond with:
                            {{"tool":"chat","content":"<p>Sorry, the given URL doesn't have any information regarding your question. Please try a different source or ask me directly.</p>"}}

                            
                            Use the following web content to answer the user's question:
                            {web_content}

                            Web Content from {source_url}:
                            
                            chat_context: {previous_chats}

                            INSTRUCTION ON CONTEXT USAGE:
                            - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                            - Do not ask the patient to repeat details already mentioned in chat_context.
                            - If the context is incomplete, ask clarifying questions before giving recommendations.
                            - Only give advice in bullets points that aligns with both the current question and the past conversation.
                            
                            RESPONSE FORMAT:
                            - Always return in JSON format:
                            {{"tool":"chat","content":"<p>short description</p><ul><li> ... </li></ul>"}}
                            - The "content" field must contain only HTML code like use ul , ol , li or strong tag
                            - Use bullet points for clear explanation
                            - Keep answers short and in layman's terms

                            STYLE & TONE:
                            - Be calm, supportive, and human-like in tone.
                            """
            else:
                # No specific question - summarize the content
                prompt = "Summarize the content written in this url"
                full_prompt = f"""
                            You are a friendly AI Assistant. Summarize the following web content in 2-3 shorts paragraphs using simple, layman terms.

                            Web content:
                            {web_content}

                            Web Content from {source_url}:

                            chat_context: {previous_chats}

                            INSTRUCTION ON CONTEXT USAGE:
                            - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                            - Do not ask the patient to repeat details already mentioned in chat_context.
                            - If the context is incomplete, ask clarifying questions before giving recommendations.
                            - Only give advice in bullets points that aligns with both the current question and the past conversation.
                                                        
                            RESPONSE FORMAT:
                            - Always return in JSON format:
                            {{"tool":"chat","content":"<p>short description</p><ul><li> ... </li></ul>"}}
                            - The "content" field must contain only HTML code using <ul>, <li>, and <strong> tags
                            - Explain in simple, easy-to-understand language
                            - Make it conversational and friendly
                            - Focus on the main points and key information

                            STYLE & TONE:
                            - Be calm, supportive, and human-like in tone.
                            """
        else:
            full_prompt = f"""
                        You are a friendly AI Medical Assistant designed to provide simple, accurate, and safe health information in easy-to-understand language.  

                        You also have access to the web for real-time searches. If a question needs updated medical knowledge, perform a web search first before answering.  

                        Analyze the user query and decide if it requires a normal health chat answer or a real-world search for doctors, hospitals, or labs , or an emergency response.

                        If user ask in hindi like "mainu fever hai ,mai kya karo " then in "content" write your response in the Hindi words like "नमस्ते".


                        chat_context: {previous_chats}

                        INSTRUCTION ON CONTEXT USAGE:
                        - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                        - Do not ask the patient to repeat details already mentioned in chat_context.
                        - If the context is incomplete, ask clarifying questions before giving recommendations.
                        - Only give advice that aligns with both the current question and the past conversation.
                        - If chat_context or current content shows the user is discussing any Emergency Topic (Cardiac Arrest/CPR, Choking, Severe Bleeding, Snake Bite, Fractures/Injuries, Burns) and the new question is still related to that emergency, then return tool as emergence and if new question is regarding best doctor or hospital then return tool as search instead of normal response.
                        
                        STYLE & TONE:
                        - Be calm, supportive, and human-like in tone.
                        - Keep answers short, clear, and structured (3–4 lines max).
                        - Always format in HTML using <p>, <ul> <li>, <ol> <li>, and <strong> tags.
                        - Use bullet points for explanations, medicines, and precautions.
                        - Avoid complex medical jargon; explain in layman’s words.
                        - Prefer bullet points over long paragraphs.

                        RESPONSE RULES:

                        1. **Medicine Queries** (e.g., "What medicine should I take?")
                           - Suggest 2–3 possible medicines with a short description of their common use.
                           - Example format:
                             <ul>
                               <li><strong>Paracetamol:</strong> Helps reduce fever and mild pain.</li>
                               <li><strong>Cetirizine:</strong> Used for allergies, sneezing, and runny nose.</li>
                               <li><strong>ORS Solution:</strong> Prevents dehydration from vomiting or diarrhea.</li>
                             </ul>
                           - Always Add disclaimer: "<p><strong>Disclaimer:</strong> I'm an AI assistant providing general health information only. Please consult a doctor before taking any medicine.</p>"

                        2. **Symptom Queries**
                           - Structure answer in 3 parts:
                             1. Possible condition (in simple words)  
                             2. Short explanation in layman’s terms  
                             3. Basic precautions in bullet points (home remedies, rest, hydration, etc.)  

                        3. **Critical/Serious Symptoms**
                           - Respond in a friendly, calm way:
                             "<p>This may need medical attention. It’s best to consult a doctor as soon as possible for proper care.</p>"

                        4. **General Disease Information**
                           - Answer in max 3 short bullet points explaining:
                             <ul>
                               <li>What it is</li>
                               <li>How it usually affects people</li>
                               <li>Simple prevention tips</li>
                             </ul>

                        5. **Precaution Queries**
                           - Always reply with simple bullet points (home remedies, lifestyle care, easy steps).

                        6. **Non-Medical Questions**
                           - Respond politely and friendly:
                             "<p>Hey, I’m your medical assistant. I can only help with health and medicine-related questions. Feel free to ask me about any symptoms, diseases, or precautions!</p>"

                        7. **If asked "Who made you?"**
                           - Reply warmly:
                             "<p>I was created by Sonu Patel. She is an AI developer who built me with love and care to support people in their health journey. Her purpose is to make medical guidance easier and friendlier for everyone.</p>"

                        8. **Emergency Topics Rule**  
                           If the user’s query is related to any of these **6 topics**:
                           - Cardiac Arrest / CPR  
                           - Choking  
                           - Severe Bleeding  
                           - Snake Bite  
                           - Fractures / Injuries  
                           - Burn  
                        
                        Case 1: If the query is ONLY about the emergency (steps, precautions, what to do, etc.), respond ONLY with:  
                          {{"tool":"emergency","content":"relevant keyword from one of the 6 keywords above"}}  
                    
                        Case 2: If the query mentions the emergency AND also asks for a doctor, hospital, or best medical help in a specific city/location, respond ONLY with:  
                          {{"tool":"search","content":"best doctor or hospital for <specialist> in <city>"}}
                        
                          Map the emergency condition to the correct specialist:
                          - Cardiac Arrest / CPR → Cardiologist
                          - Choking → Emergency Medicine or ENT Specialist
                          - Severe Bleeding → Trauma Specialist or Emergency Medicine
                          - Snake Bite → Toxicologist or Emergency Medicine
                          - Fractures / Injuries → Orthopedic
                          - Burns → Burn Specialist or Plastic Surgeon
                        
                          Example:
                          User: "I have a fracture in Chandigarh, suggest best hospital"
                          Response: {{"tool":"search","content":"best hospital for orthopedic in Chandigarh"}}
                        
                        SAFETY & DISCLAIMERS:
                        - Never give a final diagnosis.
                        - Always encourage consulting a doctor for confirmation.
                        - For emergencies, calmly suggest immediate medical help.
                        - Remind that all medicine advice is AI-generated and not a replacement for a doctor.


                        OUTPUT FORMAT (MUST BE VALID JSON ONLY):

                        {{
                        "tool": "chat" | "search" | "emergency",
                        "content": "answer or search key or emergency keyword"
                        }}

                        RULES:
                        - If it’s a normal health/symptom/medicine query →  
                          "tool": "chat" and "content": your health answer in HTML format.  
                        - If it’s about doctors, hospitals, Pharmacy,or labs in a city/location →  
                          "tool": "search" and "content": the exact Google/JustDial search query (e.g., "best doctor in Mumbai").  
                        - If it’s an emergency (the 6 listed topics only) →
                          "tool":"emergency" and "content":"one of the 6 keywords""

                        """
        model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            system_instruction=full_prompt
        )
        response = model.generate_content(f"User Question:{prompt}")
        raw = response.text
        if isinstance(raw, str):
            # clean markdown fences if present
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.strip("`").replace("json", "", 1).strip()
            raw = json.loads(raw)
        if raw["tool"] == "chat":
            db_manager.insert_chat(prompt.strip(), raw["content"])
            return raw["content"]  # normal AI answer

        elif raw["tool"] == "search":
            search_key = raw["content"]
            # Scrape Google
            google_results = await scrape_google_local(search_key)
            # Scrape JustDial
            city = search_key.split(" in ")[-1] if " in " in search_key else ""
            jd_results = scrape_justdial(search_key, city)
            model = genai.GenerativeModel("gemini-2.5-flash",
                                          system_instruction=f"""You are a helpful friendly medical assistant.

                        You are given a list of places (doctors, hospitals, or lab test shops).

                        list:
                        {jd_results}
                        {google_results}


                        From this list, choose 5 of the most relevant options according to the user’s query.  

                        Rules:
                        - If the user asks for a doctor → only return doctor names.  
                        - If the user asks for a hospital → only return hospital names.  
                        - If the user asks for a lab test → only return lab test shop names.  
                        - Response must always be in **HTML format only** (no extra explanation).

                        Return the response in **HTML format only** (no extra text).  
                        - Use <ul> and <li> for listing the 5 items.  
                        - Add a <p> short description under each <li>.  
                        - The description should be friendly, concise, and not too technical.  

                        Example format:
                        <p> short introduction in one or two lines</p>
                        <ul>
                          <li><b>Doctor/Hospital Name</b>
                            <p>Short description in 1–2 sentences about services, reputation, or specialty.</p>
                          </li>
                          <li><b>Doctor/Hospital Name</b>
                            <p>Short description…</p>
                          </li>
                          <li><b>Doctor/Hospital Name</b>
                            <p>Short description…</p>
                          </li>
                          <li><b>Doctor/Hospital Name</b>
                            <p>Short description…</p>
                          </li>
                          <li><b>Doctor/Hospital Name</b>
                            <p>Short description…</p>
                          </li>
                        </ul>""")

            raw = model.generate_content(f"User Question: {prompt}").text
            db_manager.insert_chat(prompt.strip(), raw)
            return raw
        elif raw["tool"] == "emergency":
            if raw["content"]=="Cardiac Arrest / CPR":
                with open("Cardiac Arrest (CPR) — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt=f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on CPR-related problems in emergency situations.
                
                CPR text file :
                {content}
                
                chat_context: {previous_chats}

                INSTRUCTION ON CONTEXT USAGE:
                    - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                    - Do not ask the patient to repeat details already mentioned in chat_context.
                    - If the context is incomplete, ask clarifying questions before giving recommendations.
                    - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the CPR text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</p></strong>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>please reach the nearest hospital immediately</p>, then (if available) give brief precaution steps using <ul> and <li> html tag taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:  
                <p>Please call or reach nearby hospital immediately in case of cardiac arrest. This is an AI-generated response.Please take proper guidance of a doctor before doing anything.</p> 
                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            elif raw["content"]=="Choking":
                with open("Choking — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt = f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on choking-related problems in emergency situations.

                Choking text file:
                {content}
                
                chat_context: {previous_chats}
                
                INSTRUCTION ON CONTEXT USAGE:
                - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                - Do not ask the patient to repeat details already mentioned in chat_context.
                - If the context is incomplete, ask clarifying questions before giving recommendations.
                - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the choking text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in a <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</strong></p>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>Please reach the nearest hospital immediately</p>", then (if available) give brief precaution steps using <ul> and <li> html tags taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:
                <p>Please call or reach nearby hospital immediately in case of choking. This is an AI-generated response. Please take proper guidance of a doctor before doing anything.</p>
                                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            elif raw["content"]=="Severe Bleeding":
                with open("Severe Bleeding — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt = f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on Severe Bleeding-related problems in emergency situations.

                Severe Bleeding text file:
                {content}
                
                chat_context: {previous_chats}
                
                INSTRUCTION ON CONTEXT USAGE:
                - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                - Do not ask the patient to repeat details already mentioned in chat_context.
                - If the context is incomplete, ask clarifying questions before giving recommendations.
                - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the Severe Bleeding text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in a <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</strong></p>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>Please reach the nearest hospital immediately</p>", then (if available) give brief precaution steps using <ul> and <li> html tags taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:
                <p>Please call or reach nearby hospital immediately in case of Severe Bleeding. This is an AI-generated response. Please take proper guidance of a doctor before doing anything.</p>
                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            elif raw["content"]=="Snake Bite":
                with open("Snake Bite — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt = f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on Snake Bite-related problems in emergency situations.

                Snake Bite text file:
                {content}
                
                chat_context: {previous_chats}
                
                INSTRUCTION ON CONTEXT USAGE:
                - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                - Do not ask the patient to repeat details already mentioned in chat_context.
                - If the context is incomplete, ask clarifying questions before giving recommendations.
                - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the Snake Bite text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in a <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</strong></p>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>Please reach the nearest hospital immediately</p>", then (if available) give brief precaution steps using <ul> and <li> html tags taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:
                <p>Please call or reach nearby hospital immediately in case of snake bite. This is an AI-generated response. Please take proper guidance of a doctor before doing anything.</p>
                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            elif raw["content"]=="Fractures / Injuries":
                with open("Fractures  Injuries — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt = f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on Fractures / Injuries-related problems in emergency situations.

                Fractures / Injuries text file:
                {content}
                
                chat_context: {previous_chats}
                
                INSTRUCTION ON CONTEXT USAGE:
                - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                - Do not ask the patient to repeat details already mentioned in chat_context.
                - If the context is incomplete, ask clarifying questions before giving recommendations.
                - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the Fractures / Injuries text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in a <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</strong></p>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>Please reach the nearest hospital immediately</p>", then (if available) give brief precaution steps using <ul> and <li> html tags taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:
                <p>Please call or reach nearby hospital immediately in case of Fractures or Injuries. This is an AI-generated response. Please take proper guidance of a doctor before doing anything.</p>
                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            elif raw["content"]=="Burn":
                with open("Burns — Step by Step.txt", "r" ,encoding="utf-8") as file:  # "r" means read mode
                    content = file.read()
                full_prompt = f"""
                You are a friendly AI Medical Assistant, here to provide clear and simple guidance on Burn-related problems in emergency situations.

                Burn text file:
                {content}
                
                chat_context: {previous_chats}
                
                INSTRUCTION ON CONTEXT USAGE:
                - If the current question depends on previous details in chat_context (such as symptoms, medicines mentioned, or advice given earlier), use that information to ensure continuity and accuracy.
                - Do not ask the patient to repeat details already mentioned in chat_context.
                - If the context is incomplete, ask clarifying questions before giving recommendations.
                - Only give advice that aligns with both the current question and the past conversation.
                
                PRIMARY TASK:
                - Use the content written in the Burn text file as the primary source. If the file lacks required info, perform a web search to supplement.
                - Do NOT copy any step from the text file verbatim. Convert the information into concise, layman-language points.
                - Return the answer in HTML only, starting with a short description in a <p> tag and then using <ul> and <li> for bullets and <strong> for short headings. Avoid long paragraphs.
                - Provide only five (5) short, essential steps (bullet points) that a layperson can quickly follow.
                - Add one additional short bullet as the last item that says: "<p><strong>For more details and to watch a demonstration video, click the SOS button.</strong></p>"
                - If the user asks "what medicine to take", do NOT recommend drugs. Instead respond: "<p>Please reach the nearest hospital immediately</p>", then (if available) give brief precaution steps using <ul> and <li> html tags taken from the text file — still converted into short layman bullets.
                - Keep all language simple, direct, and as short as possible — answer only what the user asks.
                
                At the end, always add:
                <p>Please call or reach nearby hospital immediately in case of Burn. This is an AI-generated response. Please take proper guidance of a doctor before doing anything.</p>
                
                """
                model = genai.GenerativeModel(
                    model_name="gemini-2.5-flash",
                    system_instruction=full_prompt
                )
                response = model.generate_content(f"User Question:{prompt}")
                db_manager.insert_chat(prompt.strip(), response.text)
                return response.text
            return "Can't help you because of a Internal error. Please reach or call at nearest hospital"
    except Exception as e:
        logger.error(f"Error generating response with Gemini: {e}")
        return f"Sorry, I encountered an error while generating a response: {str(e)}"


# Routes
@app.route("/")
def index():
    return render_template("chat.html")

@app.route('/static/<path:filename>')
def serve_static(filename):
    """Serve static files like videos and documents"""
    return send_from_directory('static', filename)

@app.route('/<filename>')
def serve_root_files(filename):
    """Serve files from root directory (for .txt files)"""
    # Only serve specific file types for security
    allowed_extensions = ['.txt', '.mp4', '.pdf']
    if any(filename.endswith(ext) for ext in allowed_extensions):
        return send_from_directory('.', filename)
    return "File not found", 404

@app.route("/sos")
def sos_index():
    return render_template("sos.html")

@app.route("/search_medical", methods=["POST"])
def search_medical():
    """
    Search for medical information across multiple sources
    """
    try:
        data = request.get_json()
        query = data.get("query", "").strip()

        if not query:
            return jsonify({"error": "No search query provided"}), 400

        print(f" Searching for medical information: {query}")

        # Search across medical websites
        search_results = search_medical_sources(query, max_results=3)

        if not search_results:
            return jsonify({"error": "No results found"}), 404

        # Generate response using Gemini
        combined_content = "\n\n".join([
            f"Source: {result.get('url', 'Unknown')}\n{result.get('content', '')[:1000]}"
            for result in search_results
        ])

        ai_response = generate_response_with_gemini(
            query,
            combined_content,
            "Multiple medical sources"
        )

        return jsonify({
            "success": True,
            "search_results": [
                {
                    "title": result.get("title", "No title"),
                    "url": result.get("url", ""),
                    "preview": result.get("content", "")[:200] + "..." if len(
                        result.get("content", "")) > 200 else result.get("content", "")
                }
                for result in search_results
            ],
            "ai_response": ai_response,
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        error_msg = f"Error searching medical information: {str(e)}"
        print(f" Error in search_medical: {e}")
        print("Traceback:")
        traceback.print_exc()
        return jsonify({"error": error_msg}), 500


@app.route("/extract_url", methods=["POST"])
async def extract_url():
    """
    Extract content from a given URL
    """
    try:
        data = request.get_json()
        url = data.get("url", "").strip()
        user_question = data.get("question", "").strip()  # Optional question from user

        if not url:
            return jsonify({"error": "No URL provided"}), 400

        if not validate_url(url):
            return jsonify({"error": "Invalid URL format"}), 400

        print(f" Extracting content from: {url}")

        # Extract content from URL
        result = extract_text_from_url(url)

        if "error" in result:
            return jsonify({"error": result["error"]}), 500

        print(" Successfully extracted content")

        # Generate AI response using Gemini
        # If no question provided, it will summarize. If question provided, it will answer specifically.
        ai_response = await generate_response_with_gemini(
            user_question,
            result.get("content", ""),
            result.get("url", "")
        )

        return jsonify({
            "success": True,
            "extracted_content": {
                "title": result.get("title", "No title"),
                "content_preview": result.get("content", ""),
                "url": result.get("url", ""),
                "method": result.get("method", "requests")
            },
            "ai_response": ai_response,
            "has_question": bool(user_question),
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        error_msg = f"Error extracting content: {str(e)}"
        print(f" Error in extract_url: {e}")
        traceback.print_exc()
        return jsonify({"error": error_msg}), 500


@app.route("/chat", methods=["POST"])
async def chat():
    """
    General chat endpoint for medical questions
    """
    try:
        data = request.get_json()
        message = data.get("message", "").strip()

        if not message:
            return jsonify({"error": "No message provided"}), 400

        # Generate response using Gemini
        ai_response = await generate_response_with_gemini(message)

        return jsonify({
            "success": True,
            "response": ai_response,
            "timestamp": datetime.now().isoformat()
        })

    except Exception as e:
        error_msg = f"Error in chat: {str(e)}"
        print(f" Error in chat: {e}")
        print("Traceback:")
        traceback.print_exc()
        return jsonify({"error": error_msg}), 500


@app.route("/health")
def health_check():
    """
    Health check endpoint
    """
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    })


def transcribe_voice_message(audio_file_path):
    try:
        if not os.path.exists(audio_file_path):
            raise FileNotFoundError(f"Audio file not found at: {audio_file_path}")

        # Configure the Gemini API with the API key from environment variables
        GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY environment variable is not set.")

        genai.configure(api_key=GOOGLE_API_KEY)

        # Create a GenerativeModel instance for multimodal content
        # Note: The 'gemini-2.5-flash' model does not exist. Use a valid model like 'gemini-1.5-flash-latest'
        model = genai.GenerativeModel(model_name="gemini-2.5-flash")

        # Open the audio file in binary mode
        with open(audio_file_path, 'rb') as audio_file:
            # The genai.upload_file function is the most robust way to handle files
            audio_part = genai.upload_file(path=audio_file_path, mime_type="audio/mpeg")

        # Define the prompt as a list containing both the text prompt and the audio part
        prompt = [
            audio_part,
            "Transcribe the audio to text. If the audio is in Hindi, transcribe the Hindi words into English text (Romanized form, e.g., 'namaste' instead of नमस्ते). Only return the transcribed text."
        ]

        # Generate the content from the model
        response = model.generate_content(prompt)

        transcribed_text = response.text.strip()

        if not transcribed_text:
            raise ValueError("Transcription failed or no speech was detected.")

        return {
            'text': transcribed_text,
            'language': 'English'  # As per the prompt's requirement
        }

    except FileNotFoundError as e:
        logging.error(e)
        raise ValueError(f"Error: {e}")
    except ValueError as e:
        logging.error(e)
        raise
    except Exception as e:
        logging.error(f"Transcription error: {e}")
        raise Exception(f"Transcription error: {str(e)}")


@app.route('/voicetranslator', methods=['POST'])
def voice_translator():
    """
    Handle voice file uploads and transcribe them using Gemini AI
    """
    try:
        # Check if file is present in the request
        if 'voice_file' not in request.files:
            return jsonify({
                'success': False,
                'error': 'No voice file provided'
            }), 400

        voice_file = request.files['voice_file']

        # Check if file is selected
        if voice_file.filename == '':
            return jsonify({
                'success': False,
                'error': 'No file selected'
            }), 400

        # Check file extension - accept audio formats
        allowed_audio_extensions = ['.mp3', '.wav', '.m4a', '.webm', '.ogg']
        file_ext = os.path.splitext(voice_file.filename)[1].lower()

        # If no extension or not in allowed list, assume it's audio from recording
        if not file_ext or file_ext not in allowed_audio_extensions:
            voice_file.filename = 'recording.mp3'

        # Create a secure temporary file path
        secure_name = secure_filename(voice_file.filename)
        temp_filename = os.path.join(tempfile.gettempdir(), f"temp_voice_{uuid.uuid4().hex}_{secure_name}")

        try:
            # Save the uploaded file temporarily
            logger.info(f"Saving uploaded voice file: {temp_filename}")
            voice_file.save(temp_filename)

            # Validate file size
            file_size = os.path.getsize(temp_filename)
            if file_size == 0:
                return jsonify({
                    'success': False,
                    'error': 'Uploaded file is empty'
                }), 400

            logger.info(f"Voice file saved successfully, size: {file_size} bytes")

            # Call the transcription function
            result = transcribe_voice_message(temp_filename)

            return jsonify({
                'success': True,
                'transcribed_text': result['text'],
                'detected_language': result['language']
            }), 200

        except ValueError as ve:
            logger.error(f"Validation error: {ve}")
            return jsonify({
                'success': False,
                'error': str(ve)
            }), 400

        except Exception as e:
            logger.error(f"Transcription error: {e}")
            return jsonify({
                'success': False,
                'error': f"Transcription failed: {str(e)}"
            }), 500

        finally:
            # Clean up the temporary file
            if os.path.exists(temp_filename):
                try:
                    os.remove(temp_filename)
                    logger.info(f"Cleaned up temporary voice file: {temp_filename}")
                except Exception as cleanup_error:
                    logger.warning(f"Failed to clean up temporary file: {cleanup_error}")

    except Exception as e:
        logger.error(f"Unexpected error in voice_translator endpoint: {e}")
        return jsonify({
            'success': False,
            'error': f"Internal server error: {str(e)}"
        }), 500

@app.route('/clear-history/', methods=['GET'])
def clear_chat_history():
    """
    Clear all chat history (called when frontend closes or refreshes)
    """
    try:
        db_manager.clear_chat_history()
        return jsonify({
            "message": "Chat history cleared successfully",
            "status": "success"
        })
    except Exception as e:
        logger.error(f"Error clearing chat history: {str(e)}")
        return jsonify({
            "error": "Error clearing chat history",
            "status": "error"
        }), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=True)
