<<<<<<< HEAD

# Medical Web Chatbot

A Flask-based medical chatbot that can extract information directly from web URLs and provide medical assistance using Google's Gemini AI.

## Features

- **Web Data Extraction**: Extract medical information directly from any URL
- **Medical Search**: Search across multiple medical websites for information
- **AI-Powered Responses**: Uses Google Gemini 2.5 Flash for intelligent medical responses
- **Multiple Extraction Methods**: Supports requests, Selenium, and newspaper3k for different types of websites
- **Modern Web Interface**: Clean, responsive UI with tabbed interface

## Prerequisites

- Python 3.8+
- Google Gemini API key
- Chrome browser (for Selenium functionality)

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd Drug_Chatbot
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Create a `.env` file in the root directory:
```env
GOOGLE_API_KEY=your_gemini_api_key_here
```

## Usage

1. Start the application:
```bash
python app.py
```

2. Open your browser and navigate to `http://localhost:8080`

3. Use the three main features:

### Chat Tab
- Ask general medical questions
- Get AI-powered responses based on medical knowledge

### Extract from URL Tab
- Paste any medical website URL
- Optionally ask a specific question about the content
- Get extracted content and AI analysis

### Medical Search Tab
- Search for medical topics across multiple sources
- Get results from reliable medical websites
- Receive AI-generated summaries

## API Endpoints

- `GET /` - Main chat interface
- `POST /extract_url` - Extract content from URL
- `POST /search_medical` - Search medical information
- `POST /chat` - General medical chat
- `GET /health` - Health check

## Web Extraction Methods

The chatbot uses multiple extraction methods to handle different types of websites:

1. **Newspaper3k**: Best for news articles and blog posts
2. **Requests + BeautifulSoup**: Fast extraction for static websites
3. **Selenium**: Handles JavaScript-heavy websites

## Supported Medical Sources

The search functionality includes:
- Mayo Clinic
- WebMD
- MedlinePlus
- NHS UK
- CDC

## Configuration

You can modify the following in `src/helpers.py`:
- Medical website sources
- Extraction timeouts
- WebDriver options
- Content length limits

## Troubleshooting

- **Chrome Driver Issues**: The app automatically downloads ChromeDriver using webdriver-manager
- **API Key Errors**: Ensure your Google Gemini API key is correctly set in the `.env` file
- **Extraction Failures**: Some websites may block automated access; try different extraction methods

## Security Notes

- Always validate URLs before extraction
- Be cautious with user-provided URLs
- Consider implementing rate limiting for production use

## License

This project is licensed under the MIT License - see the LICENSE file for details.


=======
# Medical-AI-Assistant-Chatbot
>>>>>>> 00d35eb2ddd5bbfe4eb57c7eea6e295f1da08a47
