import nltk
import os
import ssl
def setup_nltk():
    """Download required NLTK data packages"""
    print("Setting up NLTK data packages...")
    
    # Fix SSL certificate issues on macOS/some systems
    try:
        _create_unverified_https_context = ssl._create_unverified_context
    except AttributeError:
        pass
    else:
        ssl._create_default_https_context = _create_unverified_https_context
    
    # Create nltk_data directory if it doesn't exist
    nltk_data_path = os.path.expanduser('~/nltk_data')
    if not os.path.exists(nltk_data_path):
        os.makedirs(nltk_data_path)
    
    try:
        # Try to find punkt_tab first (newer version)
        nltk.data.find('tokenizers/punkt_tab')
        print("✓ punkt_tab already available")
    except LookupError:
        print("Downloading punkt_tab tokenizer...")
        nltk.download('punkt_tab', quiet=False)
        print("✓ punkt_tab downloaded")
    # Download with error handling
    packages_to_download = ['punkt_tab', 'punkt']
    
    try:
        # Fallback to punkt (older version)
        nltk.data.find('tokenizers/punkt')
        print("✓ punkt already available")
    except LookupError:
        print("Downloading punkt tokenizer...")
        nltk.download('punkt', quiet=False)
        print("✓ punkt downloaded")
    for package in packages_to_download:
        try:
            nltk.data.find(f'tokenizers/{package}')
            print(f"✓ {package} already available")
        except LookupError:
            try:
                print(f"Downloading {package} tokenizer...")
                nltk.download(package, quiet=False)
                print(f"✓ {package} downloaded")
            except Exception as e:
                print(f"⚠ Failed to download {package}: {e}")
                # Try alternative download method
                try:
                    print(f"Trying alternative download for {package}...")
                    nltk.download(package, download_dir=nltk_data_path, quiet=False)
                    print(f"✓ {package} downloaded via alternative method")
                except Exception as e2:
                    print(f"✗ Could not download {package}: {e2}")
    
    print("✓ NLTK setup complete!")
    print(f"NLTK data stored in: {nltk_data_path}")
if __name__ == "__main__":
    setup_nltk()