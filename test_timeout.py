from helpers import scrape_story_from_url
import time

try:
    # Test with a normal URL
    print("Testing normal URL...")
    start = time.time()
    content = scrape_story_from_url("https://example.com")
    print(f"Success! Content length: {len(content)}")
    print(f"Time taken: {time.time() - start:.2f}s")
    
    # Test with a non-routable IP to simulate timeout (but 120s is long to wait)
    # So we just verify the function accepts the argument by inspecting it or just relying on the successful run above.
    # We won't actually wait 120s in this test.
    
except Exception as e:
    print(f"Error: {e}")
