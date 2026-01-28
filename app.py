from flask import Flask, request, jsonify, render_template
from flask_pymongo import PyMongo
from datetime import datetime
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)

# MongoDB Configuration
app.config["MONGO_URI"] = os.getenv("MONGO_URI", "mongodb://localhost:27017/github_webhooks")
mongo = PyMongo(app)

# Webhook endpoint to receive GitHub events
@app.route('/webhook', methods=['POST'])
def webhook():
    try:
        # Get the event type from headers
        event_type = request.headers.get('X-GitHub-Event')
        payload = request.json
        
        # Initialize data dictionary
        data = {
            'timestamp': datetime.utcnow()
        }
        
        # Handle PUSH event
        if event_type == 'push':
            # Extract branch name from ref (refs/heads/branch_name)
            ref = payload.get('ref', '')
            to_branch = ref.split('/')[-1] if ref else 'unknown'
            
            data['author'] = payload.get('pusher', {}).get('name', 'Unknown')
            data['action'] = 'push'
            data['to_branch'] = to_branch
            data['from_branch'] = None
            
        # Handle PULL_REQUEST event
        elif event_type == 'pull_request':
            pr = payload.get('pull_request', {})
            
            data['author'] = pr.get('user', {}).get('login', 'Unknown')
            data['action'] = 'pull_request'
            data['from_branch'] = pr.get('head', {}).get('ref', 'unknown')
            data['to_branch'] = pr.get('base', {}).get('ref', 'unknown')
            
        # Handle MERGE event (when PR is merged)
        elif event_type == 'pull_request' and payload.get('action') == 'closed':
            pr = payload.get('pull_request', {})
            
            # Check if it was actually merged
            if pr.get('merged', False):
                data['author'] = pr.get('merged_by', {}).get('login', 'Unknown')
                data['action'] = 'merge'
                data['from_branch'] = pr.get('head', {}).get('ref', 'unknown')
                data['to_branch'] = pr.get('base', {}).get('ref', 'unknown')
            else:
                # PR was closed but not merged, skip it
                return jsonify({'status': 'ignored', 'message': 'PR closed without merge'}), 200
        else:
            # Unsupported event type
            return jsonify({'status': 'ignored', 'message': f'Event type {event_type} not supported'}), 200
        
        # Insert into MongoDB
        mongo.db.events.insert_one(data)
        
        return jsonify({'status': 'success', 'message': 'Event stored successfully'}), 200
        
    except Exception as e:
        print(f"Error processing webhook: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

# API endpoint to fetch latest events
@app.route('/api/events', methods=['GET'])
def get_events():
    try:
        # Get the last timestamp from query parameter (if provided)
        last_timestamp = request.args.get('last_timestamp')
        
        # Build query
        query = {}
        if last_timestamp:
            try:
                last_dt = datetime.fromisoformat(last_timestamp)
                query['timestamp'] = {'$gt': last_dt}
            except:
                pass
        
        # Fetch events from MongoDB, sorted by timestamp (newest first)
        events = list(mongo.db.events.find(query).sort('timestamp', -1).limit(50))
        
        # Convert ObjectId to string and format timestamp
        for event in events:
            event['_id'] = str(event['_id'])
            event['timestamp'] = event['timestamp'].isoformat()
        
        return jsonify({'status': 'success', 'events': events}), 200
        
    except Exception as e:
        print(f"Error fetching events: {str(e)}")
        return jsonify({'status': 'error', 'message': str(e)}), 500

# Home page route
@app.route('/')
def index():
    return render_template('index.html')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)