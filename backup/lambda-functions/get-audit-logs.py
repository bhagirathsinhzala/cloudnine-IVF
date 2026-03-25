import json
import boto3
import uuid
import os
from datetime import datetime, timedelta
from decimal import Decimal
from boto3.dynamodb.conditions import Key, Attr

dynamodb = boto3.resource('dynamodb')
audit_table = dynamodb.Table(os.environ['AUDIT_TABLE'])

CORS_HEADERS = {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': 'Content-Type,Authorization',
    'Access-Control-Allow-Methods': 'GET,POST,OPTIONS'
}

def decimal_default(obj):
    """JSON serializer for Decimal objects"""
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError

def handle_post(event):
    """Write a single audit log entry (used for frontend-only events like STOP_WAITING)"""
    try:
        body = json.loads(event.get('body', '{}'))
        entry = {
            'auditId':       str(uuid.uuid4()),
            'timestamp':     datetime.utcnow().isoformat() + 'Z',
            'user_id':       body.get('userId', 'unknown'),
            'user_email':    body.get('userEmail', 'unknown'),
            'user_name':     body.get('userName', 'unknown'),
            'user_role':     body.get('userRole', 'unknown'),
            'action':        body.get('action', 'UNKNOWN'),
            'resource_type': 'validation',
            'resource_id':   body.get('sessionId', 'unknown'),
            'result':        body.get('result', 'info')
        }
        if body.get('sessionId'): entry['session_id'] = body['sessionId']
        if body.get('stage'):     entry['stage']      = body['stage']
        if body.get('metadata'):  entry['details']    = body['metadata']

        audit_table.put_item(Item=entry)
        print(f"✅ Audit logged: {entry['action']} by {entry['user_email']}")
        return {
            'statusCode': 200,
            'headers': CORS_HEADERS,
            'body': json.dumps({'success': True})
        }
    except Exception as e:
        print(f"❌ Failed to write audit log: {str(e)}")
        return {
            'statusCode': 500,
            'headers': CORS_HEADERS,
            'body': json.dumps({'error': str(e)})
        }

def lambda_handler(event, context):
    method = event.get('httpMethod', 'GET')

    # CORS preflight
    if method == 'OPTIONS':
        return {'statusCode': 200, 'headers': CORS_HEADERS, 'body': ''}

    # POST — write a new audit entry
    if method == 'POST':
        return handle_post(event)

    # GET — existing logic below (unchanged)
    """
    Get audit logs with optional filtering
    Query parameters:
    - start_date: ISO format date (default: 7 days ago)
    - end_date: ISO format date (default: now)
    - action: Filter by action type
    - stage: Filter by stage
    - user_email: Filter by user email
    - session_id: Filter by session ID
    - limit: Number of records (default: 100, max: 500)
    """
    try:
        # Parse query parameters
        params = event.get('queryStringParameters') or {}
        
        # Date range (default: last 7 days)
        end_date = params.get('end_date', datetime.utcnow().isoformat())
        start_date = params.get('start_date', (datetime.utcnow() - timedelta(days=7)).isoformat())
        
        # Filters
        action_filter = params.get('action')
        stage_filter = params.get('stage')
        user_email = params.get('user_email')
        session_id = params.get('session_id')
        limit = min(int(params.get('limit', 100)), 500)
        
        # Scan with filters
        scan_kwargs = {}
        
        # Build filter expression
        filter_expressions = []
        expression_values = {}
        expression_names = {'#ts': 'timestamp'}
        
        # Date range filter
        filter_expressions.append('(#ts BETWEEN :start_date AND :end_date)')
        expression_values[':start_date'] = start_date
        expression_values[':end_date'] = end_date
        
        if action_filter:
            filter_expressions.append('#action = :action')
            expression_values[':action'] = action_filter
            expression_names['#action'] = 'action'
        
        if stage_filter:
            filter_expressions.append('#stage = :stage')
            expression_values[':stage'] = stage_filter
            expression_names['#stage'] = 'stage'
        
        if user_email:
            filter_expressions.append('contains(#user_email, :user_email)')
            expression_values[':user_email'] = user_email
            expression_names['#user_email'] = 'user_email'
        
        if session_id:
            filter_expressions.append('#session_id = :session_id')
            expression_values[':session_id'] = session_id
            expression_names['#session_id'] = 'session_id'
        
        # Combine filters
        if filter_expressions:
            scan_kwargs['FilterExpression'] = ' AND '.join(filter_expressions)
            scan_kwargs['ExpressionAttributeValues'] = expression_values
            scan_kwargs['ExpressionAttributeNames'] = expression_names
        
        # Scan table
        response = audit_table.scan(**scan_kwargs)
        items = response.get('Items', [])
        
        # Sort by timestamp (newest first)
        items.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        # Get summary statistics
        total_count = len(items)
        action_counts = {}
        for item in items:
            action = item.get('action', 'UNKNOWN')
            action_counts[action] = action_counts.get(action, 0) + 1
        
        return {
            'statusCode': 200,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                'Access-Control-Allow-Methods': 'GET,POST,OPTIONS'
            },
            'body': json.dumps({
                'logs': items,
                'total_count': total_count,
                'action_counts': action_counts,
                'filters_applied': {
                    'start_date': start_date,
                    'end_date': end_date,
                    'action': action_filter,
                    'stage': stage_filter,
                    'user_email': user_email,
                    'session_id': session_id
                }
            }, default=decimal_default)
        }
        
    except Exception as e:
        print(f"Error getting audit logs: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            },
            'body': json.dumps({
                'error': 'Failed to retrieve audit logs',
                'message': str(e)
            })
        }
