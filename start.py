#!/usr/bin/env python3
"""
Medical Web Chatbot Startup Script
This script helps you start the medical chatbot application.
"""

import os
import sys
from pathlib import Path

def check_environment():
    """Check if required environment variables are set"""
    print(" Checking environment...")
    
    # Check for .env file
    env_file = Path(".env")
    if not env_file.exists():
        print(" No .env file found!")
        print(" Please create a .env file with your Google Gemini 2.5 Flash API key:")
        print("   GOOGLE_API_KEY=your_api_key_here")
        return False
    
    # Check for required API key
    from dotenv import load_dotenv
    load_dotenv()
    
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        print(" GOOGLE_API_KEY not found in .env file!")
        print("Please add your Google Gemini API key to the .env file")
        return False
    
    print(" Environment variables loaded successfully")
    return True

def check_dependencies():
    """Check if required packages are installed"""
    print("🔍 Checking dependencies...")
    
    required_packages = [
        'flask',
        'google.generativeai',
        'requests',
        'beautifulsoup4',
        'selenium',
        'newspaper3k'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print(f" Missing packages: {', '.join(missing_packages)}")
        print("Please install missing packages with: pip install -r requirements.txt")
        return False
    
    print("All required packages are installed")
    return True

def main():
    """Main startup function"""
    print("Medical Web Chatbot Startup")
    print("=" * 40)
    
    # Check environment
    if not check_environment():
        sys.exit(1)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    print("\n All checks passed! Starting the application...")
    print(" The chatbot will be available at: http://localhost:8080")
    print(" Available features:")
    print("   - Chat: Ask medical questions")
    print("   - Extract from URL: Get info from medical websites")
    print("   - Medical Search: Search across medical sources")
    print("\n Press Ctrl+C to stop the application")
    print("=" * 40)
    
    # Import and run the app
    try:
        from app import app
        app.run(host="0.0.0.0", port=8080, debug=True)
    except KeyboardInterrupt:
        print("\n Goodbye!")
    except Exception as e:
        print(f"\n Error starting application: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
