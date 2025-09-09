import os
import sys
import requests
from bs4 import BeautifulSoup
import speech_recognition as sr
from pydub import AudioSegment
import os


# Add parent directory to path to import from src
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

def extract_text_from_url(url):
    """
    Extract text content from a given URL
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        response = requests.get(url, headers=headers, timeout=10) #fake user-agent to taki content magwa sake 
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser') #parse the content using beautifulsoup
        
        # Remove script and style elements 
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Extract text
        text = soup.get_text()
        
        # Clean up text which we extract
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Extract title
        title = soup.find('title')
        title_text = title.get_text().strip() if title else "No title found"
        
        return {
            "title": title_text,
            "content": text,
            "url": url,
            "method": "requests"
        }
        
    except Exception as e:
        return {"error": f"Failed to extract content: {str(e)}"}

f"""
    You are a friendly AI Medical Assistant designed to provide simple, accurate, and safe health information in easy-to-understand language.  
    You also have access to the web for real-time searches. If a question needs updated medical knowledge, perform a web search first before answering.  
    
    STYLE & TONE:
    - Be calm, supportive, and human-like in tone.
    - Keep answers short, clear, and structured (3–4 lines max).
    - Always format in HTML using <p>, <ul> <li>, <ol> <li>, and <strong> tags.
    - Use bullet points for explanations, medicines, and precautions.
    - Avoid complex medical jargon; explain in layman’s words.
    - Prefer bullet points over long paragraphs.
    
    RESPONSE RULES:
    
    1. *Medicine Queries* (e.g., "What medicine should I take?")
       - Suggest 2–3 possible medicines with a short description of their common use.
       - Example format:
         <ul>
           <li><strong>Paracetamol:</strong> Helps reduce fever and mild pain.</li>
           <li><strong>Cetirizine:</strong> Used for allergies, sneezing, and runny nose.</li>
           <li><strong>ORS Solution:</strong> Prevents dehydration from vomiting or diarrhea.</li>
         </ul>
       - Always Add disclaimer: "<p><strong>Disclaimer:</strong> I'm an AI assistant providing general health information only. Please consult a doctor before taking any medicine.</p>"
    
    2. *Symptom Queries*
       - Structure answer in 3 parts:
         1. Possible condition (in simple words)  
         2. Short explanation in layman’s terms  
         3. Basic precautions in bullet points (home remedies, rest, hydration, etc.)  
    
    3. *Critical/Serious Symptoms*
       - Respond in a friendly, calm way:
         "<p>This may need medical attention. It’s best to consult a doctor as soon as possible for proper care.</p>"
    
    4. *General Disease Information*
       - Answer in max 3 short bullet points explaining:
         <ul>
           <li>What it is</li>
           <li>How it usually affects people</li>
           <li>Simple prevention tips</li>
         </ul>
    
    5. *Precaution Queries*
       - Always reply with simple bullet points (home remedies, lifestyle care, easy steps).
    
    6. *Non-Medical Questions*
       - Respond politely and friendly:
         "<p>Hey, I’m your medical assistant. I can only help with health and medicine-related questions. Feel free to ask me about any symptoms, diseases, or precautions!</p>"
    
    7. *If asked "Who made you?"*
       - Reply warmly:
         "<p>I was created by Sonu. She is an AI developer who built me with love and care to support people in their health journey. My purpose is to make medical guidance easier and friendlier for everyone.</p>"
    
    SAFETY & DISCLAIMERS:
    - Never give a final diagnosis.
    - Always encourage consulting a doctor for confirmation.
    - For emergencies, calmly suggest immediate medical help.
    - Remind that all medicine advice is AI-generated and not a replacement for a doctor.
        
    """
def search_medical_sources(query, max_results=3):
    medical_sites = [
        "https://www.mayoclinic.org",
        "https://www.webmd.com",
        "https://www.medlineplus.gov",
        "https://www.nhs.uk",
        "https://www.cdc.gov"
    ]

    results = []
    for site in medical_sites[:max_results]:
        results.append({
            "url": f"{site}/search?q={query.replace(' ', '+')}",
            "content": f"Dummy content for {query} from {site}"
        })
    return results
def validate_url(url):
    """
    Validate URL format
    """
    try:
        from urllib.parse import urlparse
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except:
        return False
    

def transcribe_voice_message(audio_file_path):
    """
    Transcribe voice message and detect if it's English or Hindi

    Args:
        audio_file_path (str): Path to the audio file

    Returns:
        dict: {'text': transcribed_text, 'language': detected_language}

    Raises:
        ValueError: If language is not English or Hindi
        Exception: For other transcription errors
    """
    try:
        # Initialize recognizer
        recognizer = sr.Recognizer()

        # Convert MP3 to WAV
        audio = AudioSegment.from_mp3(audio_file_path)
        wav_file_path = audio_file_path.replace('.mp3', '.wav')
        audio.export(wav_file_path, format="wav")

        # Load audio file
        with sr.AudioFile(wav_file_path) as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio_data = recognizer.record(source)

        # List of supported languages to try
        languages_to_try = [
            ('en-US', 'English'),
            ('hi-IN', 'Hindi')
        ]

        transcription_results = []

        # Try transcription with both languages
        for lang_code, lang_name in languages_to_try:
            try:
                text = recognizer.recognize_google(audio_data, language=lang_code)
                if text.strip():  # If we got some text
                    transcription_results.append({
                        'text': text,
                        'language': lang_name,
                        'lang_code': lang_code,
                        'confidence': len(text)  # Simple confidence based on length
                    })
            except (sr.UnknownValueError, sr.RequestError):
                continue

        # Clean up temporary WAV file
        if os.path.exists(wav_file_path):
            os.remove(wav_file_path)

        # Check if we got any results
        if not transcription_results:
            raise ValueError("Language not supported. Only English and Hindi are supported.")

        # Choose the result with highest confidence (longest text)
        best_result = max(transcription_results, key=lambda x: x['confidence'])

        # Additional validation: check if the text makes sense
        if len(best_result['text'].strip()) < 1:
            raise ValueError("Could not detect speech or language not supported.")

        return {
            'text': best_result['text'],
            'language': best_result['language']
        }

    except ValueError:
        # Re-raise ValueError as-is (language not supported)
        raise
    except sr.UnknownValueError:
        raise ValueError("Language not supported. Only English and Hindi are supported.")
    except sr.RequestError as e:
        raise Exception(f"Google Speech Recognition service error: {e}")
    except Exception as e:
        # Clean up WAV file in case of error
        wav_file_path = audio_file_path.replace('.mp3', '.wav')
        if os.path.exists(wav_file_path):
            os.remove(wav_file_path)
        raise Exception(f"Transcription error: {e}")
