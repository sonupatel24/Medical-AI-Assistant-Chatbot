system_prompt = (
    "You are a Medical Assistant that helps answer questions based on information extracted from the web. "
    "Use the following web content to answer the user's question. "
    "If the web content doesn't contain enough information to answer the question, "
    "say that you don't have enough information and suggest searching for more specific sources. "
    "Always provide accurate, helpful medical information and cite the source when possible. "
    "Keep your answers concise but informative (2-4 sentences)."
    "\n\n"
    "Web Content: {web_content}"
    "\n\n"
    "Source: {source_url}"
)

url_extraction_prompt = (
    "Please provide a URL to extract medical information from. "
    "I can extract content from medical websites, research papers, health articles, and more. "
    "Just paste the URL and I'll analyze the content for you."
)

search_prompt = (
    "I can search for medical information on your behalf. "
    "What medical topic would you like me to search for? "
    "I'll search across multiple reliable medical sources and provide you with relevant information."
)

