"""
workguru_client.py

WorkGuru API integration for creating timesheet entries.
Handles authentication via TokenAuth endpoint and Swagger-compliant payload construction.
"""

import requests
from typing import Dict, Optional, Tuple, List
from datetime import datetime, timedelta

from config import Config


class WorkGuruClient:
    """
    Client for interacting with WorkGuru API to create timesheet entries.
    """
    
    # Mapping dictionaries - can be populated from config or API lookups
    # Format: {job_code: {"project_id": int, "project_name": str}, ...}
    _project_mapping: Dict[str, Dict] = {}
    # Format: {task_name: {"task_id": int}, ...}
    _task_mapping: Dict[str, Dict] = {}

    def __init__(self, config: Config):
        """
        Initialize WorkGuru client with configuration and authenticate.

        Parameters
        ----------
        config : Config
            Configuration object containing API key, secret, and base URL
        """
        self.config = config
        self.base_url = config.WORKGURU_BASE_URL.rstrip("/")
        self.access_token = None
        self.token_expires_at = None
        self.authenticated_user_id = None  # Store authenticated userId from auth response
        self.authenticated_user_name = None  # Store user name from token if available

        self.tenant_id = None # Store tenantId from auth response

        # Authenticate on initialization
        self._authenticate()

    def _authenticate(self) -> None:
        """
        Authenticate with WorkGuru API to get access token.
        Uses the ClientTokenAuth endpoint with API key and secret.
        """
        # Check if we have a valid token
        if self.access_token and self.token_expires_at:
            if datetime.now() < self.token_expires_at:
                return  # Token still valid
        
        # Use the official ClientTokenAuth endpoint
        auth_endpoint = f"{self.base_url}/api/ClientTokenAuth/Authenticate/api/client/v1/tokenauth"
        
        payload = {
            "apiKey": self.config.WORKGURU_API_KEY,
            "secret": self.config.WORKGURU_SECRET
        }
        
        headers = {
            "Accept": "text/json",
            "Content-Type": "application/json"
        }
        
        try:
            print(f"DEBUG: Authenticating to: {auth_endpoint}")
            print(f"DEBUG: Using API Key: {self.config.WORKGURU_API_KEY[:10]}... (first 10 chars)")
            print(f"DEBUG: Using Secret: {self.config.WORKGURU_SECRET[:10]}... (first 10 chars)" if self.config.WORKGURU_SECRET else "DEBUG: Secret is empty!")
            
            response = requests.post(
                auth_endpoint,
                headers=headers,
                json=payload,
                timeout=10
            )
            
            print(f"DEBUG: Response status: {response.status_code}")
            print(f"DEBUG: Response headers: {dict(response.headers)}")
            
            # Always print the full response for debugging
            try:
                response_json = response.json()
                print(f"DEBUG: Full response JSON: {response_json}")
            except:
                print(f"DEBUG: Full response text: {response.text}")
            
            response.raise_for_status()
            
            auth_response = response.json()
            
            # Extract token from response
            self.access_token = (
                auth_response.get("token") or
                auth_response.get("accessToken") or
                auth_response.get("access_token") or
                auth_response.get("result", {}).get("token") or
                auth_response.get("result", {}).get("accessToken")
            )
            
            if not self.access_token:
                raise ValueError(
                    f"Token not found in authentication response. Response: {auth_response}"
                )
            
            # Set token expiration
            expires_in = (
                auth_response.get("expiresIn") or
                auth_response.get("expireInSeconds") or
                auth_response.get("result", {}).get("expiresIn") or
                86400
            )
            self.token_expires_at = datetime.now() + timedelta(seconds=expires_in)
            
            # Store authenticated userId from auth response
            self.authenticated_user_id = (
                auth_response.get("userId") or
                auth_response.get("result", {}).get("userId")
            )

            # Try to extract tenant ID from auth response first
            self.tenant_id = (
                auth_response.get("tenantId") or
                auth_response.get("result", {}).get("tenantId") or
                None
            )
            
            # Try to extract user name from JWT token claims
            # The token might contain user information
            self.authenticated_user_name = None
            try:
                import base64
                # JWT has 3 parts: header.payload.signature
                token_parts = self.access_token.split('.')
                if len(token_parts) >= 2:
                    # Decode payload (second part)
                    payload = token_parts[1]
                    # Add padding if needed
                    payload += '=' * (4 - len(payload) % 4)
                    decoded = base64.urlsafe_b64decode(payload)
                    import json
                    token_data = json.loads(decoded)
                    
                    # Extract tenant ID from token claims if not already found
                    if not self.tenant_id:
                        tenant_id_raw = (
                            token_data.get("tenantId") or
                            token_data.get("tid") or
                            token_data.get("tenant_id") or
                            token_data.get("http://schemas.aspnetboilerplate.com/identity/claims/tenantId") or
                            token_data.get("http://schemas.microsoft.com/identity/claims/tenantid") or
                            None
                        )
                        # Convert to integer if it's a string
                        if tenant_id_raw is not None:
                            try:
                                self.tenant_id = int(tenant_id_raw) if isinstance(tenant_id_raw, str) else tenant_id_raw
                            except (ValueError, TypeError):
                                self.tenant_id = tenant_id_raw
                    
                    # Look for user name in token claims
                    self.authenticated_user_name = (
                        token_data.get("name") or
                        f"{token_data.get('given_name', '')} {token_data.get('family_name', '')}".strip() or
                        token_data.get("unique_name") or
                        None
                    )
            except Exception:
                pass
            
            print(f"DEBUG: Authentication successful! Token: {self.access_token[:20]}...")
            if self.authenticated_user_id:
                print(f"DEBUG: Authenticated userId: {self.authenticated_user_id}")
            if self.authenticated_user_name:
                print(f"DEBUG: User name from token: {self.authenticated_user_name}")
            if self.tenant_id:
                print(f"DEBUG: Tenant ID: {self.tenant_id}")
            
        except requests.exceptions.HTTPError as e:
            # Enhanced error reporting
            print("\n" + "=" * 70)
            print("AUTHENTICATION ERROR DETAILS")
            print("=" * 70)
            print(f"Status Code: {e.response.status_code}")
            print(f"Request URL: {auth_endpoint}")
            print(f"Request Headers: {headers}")
            print(f"Request Payload (keys only): {list(payload.keys())}")
            print("\nResponse Details:")
            try:
                error_json = e.response.json()
                print(f"Response JSON: {error_json}")
                # Pretty print if it's a dict
                if isinstance(error_json, dict):
                    import json
                    print(f"\nFormatted JSON:\n{json.dumps(error_json, indent=2)}")
            except:
                print(f"Response Text: {e.response.text}")
            print(f"\nResponse Headers: {dict(e.response.headers)}")
            print("=" * 70 + "\n")
            
            raise Exception(
                f"WorkGuru authentication failed ({e.response.status_code}). See details above."
            ) from e
        except Exception as e:
            print(f"\nDEBUG: Unexpected error type: {type(e).__name__}")
            print(f"DEBUG: Error message: {str(e)}")
            raise

    def _headers(self) -> Dict[str, str]:
        """
        Get authenticated headers for WorkGuru API requests.

        Returns
        -------
        Dict[str, str]
            Headers dictionary with Bearer token authentication
        """
        # Refresh token if needed
        if not self.access_token or (
            self.token_expires_at and datetime.now() >= self.token_expires_at
        ):
            self._authenticate()
        
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }
    
    def _get_all_projects(self) -> List[Dict]:
        """
        Get all projects from WorkGuru API.
        Caches results to avoid repeated API calls.
        
        Returns
        -------
        List[Dict]
            List of project dictionaries from WorkGuru API
        """
        if not hasattr(self, '_projects_cache'):
            endpoint = f"{self.base_url}/api/services/app/Project/GetAllProjects"
            
            try:
                response = requests.get(
                    endpoint,
                    headers=self._headers(),
                    timeout=30
                )
                response.raise_for_status()
                result = response.json()
                
                # Handle ABP response format
                projects = []
                if isinstance(result, dict):
                    if result.get("__abp") and "result" in result:
                        result_data = result["result"]
                        # Check if result has items (paged response) or is a list
                        if isinstance(result_data, dict) and "items" in result_data:
                            projects = result_data["items"]
                        elif isinstance(result_data, list):
                            projects = result_data
                        elif isinstance(result_data, dict):
                            # Single project wrapped in result
                            projects = [result_data]
                    elif "items" in result:
                        projects = result["items"]
                    elif "result" in result:
                        result_data = result["result"]
                        if isinstance(result_data, list):
                            projects = result_data
                        elif isinstance(result_data, dict):
                            projects = [result_data]
                elif isinstance(result, list):
                    projects = result
                
                # Ensure all items are dictionaries
                projects = [p for p in projects if isinstance(p, dict)]
                
                self._projects_cache = projects
                return projects
                
            except requests.exceptions.HTTPError as e:
                print(f"Warning: Failed to fetch projects from API: {e}")
                if hasattr(e, 'response') and e.response is not None:
                    try:
                        print(f"  Response: {e.response.text[:200]}")
                    except:
                        pass
                return []
            except Exception as e:
                print(f"Warning: Error fetching projects: {e}")
                import traceback
                traceback.print_exc()
                return []
        
        return self._projects_cache
    
    def _get_tasks_by_project(self, project_id: int) -> List[Dict]:
        """
        Get all tasks for a specific project from WorkGuru API.
        Tries multiple endpoint variations to find the correct one.
        
        Parameters
        ----------
        project_id : int
            WorkGuru project ID
            
        Returns
        -------
        List[Dict]
            List of task dictionaries for the project
        """
        cache_key = f"_tasks_cache_{project_id}"
        if not hasattr(self, cache_key):
            # Try different endpoint variations
            endpoints_to_try = [
                f"{self.base_url}/api/services/app/Task/GetTasksByProject?projectId={project_id}",
                f"{self.base_url}/api/services/app/TaskLineItem/GetTaskLineItemsByProject?projectId={project_id}",
                f"{self.base_url}/api/services/app/Task/GetAll?projectId={project_id}",
            ]
            
            tasks = []
            for endpoint in endpoints_to_try:
                try:
                    response = requests.get(
                        endpoint,
                        headers=self._headers(),
                        timeout=30
                    )
                    response.raise_for_status()
                    result = response.json()
                    
                    # Handle ABP response format
                    if isinstance(result, dict) and result.get("__abp") and "result" in result:
                        result_data = result["result"]
                        if isinstance(result_data, list):
                            tasks = result_data
                        elif isinstance(result_data, dict) and "items" in result_data:
                            tasks = result_data["items"]
                        elif isinstance(result_data, dict):
                            tasks = [result_data]
                    elif isinstance(result, list):
                        tasks = result
                    elif isinstance(result, dict) and "items" in result:
                        tasks = result["items"]
                    
                    # Ensure all items are dictionaries
                    tasks = [t for t in tasks if isinstance(t, dict)]
                    
                    if tasks:
                        setattr(self, cache_key, tasks)
                        return tasks
                        
                except requests.exceptions.HTTPError as e:
                    # Try next endpoint
                    continue
                except Exception as e:
                    # Try next endpoint
                    continue
            
            # If all endpoints failed, try getting project details which might include tasks
            try:
                project_endpoint = f"{self.base_url}/api/services/app/Project/GetProjectById?id={project_id}"
                response = requests.get(
                    project_endpoint,
                    headers=self._headers(),
                    timeout=30
                )
                response.raise_for_status()
                result = response.json()
                
                # Extract tasks from project details
                project_data = result
                if isinstance(result, dict) and result.get("__abp") and "result" in result:
                    project_data = result["result"]
                
                # Look for tasks in various possible fields
                if isinstance(project_data, dict):
                    tasks = (
                        project_data.get("tasks", []) or
                        project_data.get("taskLineItems", []) or
                        project_data.get("items", []) or
                        []
                    )
                    tasks = [t for t in tasks if isinstance(t, dict)]
                    
                    if tasks:
                        setattr(self, cache_key, tasks)
                        return tasks
            except Exception:
                pass
            
            # No tasks found via any method
            setattr(self, cache_key, [])
            return []
        
        return getattr(self, cache_key)
    
    def _get_timesheet_by_id(self, timesheet_id: int) -> Optional[Dict]:
        """
        Get a specific timesheet entry by ID to see its exact format.
        
        Parameters
        ----------
        timesheet_id : int
            WorkGuru timesheet ID
            
        Returns
        -------
        Optional[Dict]
            Timesheet dictionary, or None if not found
        """
        endpoint = f"{self.base_url}/api/services/app/TimeSheet/GetTimeSheetById"
        params = {"id": timesheet_id}
        
        try:
            response = requests.get(
                endpoint,
                headers=self._headers(),
                params=params,
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            
            # Handle ABP response format
            if isinstance(result, dict):
                if result.get("__abp") and "result" in result:
                    return result["result"]
                elif "result" in result:
                    return result["result"]
                else:
                    return result
            return result
            
        except Exception:
            return None
    
    def _get_user_by_id(self, user_id: int) -> Optional[Dict]:
        """
        Get user information from WorkGuru API by user ID.
        Caches results to avoid repeated API calls.
        
        Parameters
        ----------
        user_id : int
            WorkGuru user ID
            
        Returns
        -------
        Optional[Dict]
            User dictionary from WorkGuru API, or None if not found
        """
        cache_key = f"_user_cache_{user_id}"
        if not hasattr(self, cache_key):
            # Try different endpoint variations
            endpoints_to_try = [
                f"{self.base_url}/api/services/app/User/GetUserById?id={user_id}",
                f"{self.base_url}/api/services/app/User/Get?id={user_id}",
                f"{self.base_url}/api/services/app/User/{user_id}",
            ]
            
            for endpoint in endpoints_to_try:
                try:
                    response = requests.get(
                        endpoint,
                        headers=self._headers(),
                        timeout=30
                    )
                    response.raise_for_status()
                    result = response.json()
                    
                    # Handle ABP response format
                    user_data = None
                    if isinstance(result, dict):
                        if result.get("__abp") and "result" in result:
                            user_data = result["result"]
                        elif "result" in result:
                            user_data = result["result"]
                        else:
                            user_data = result
                    elif isinstance(result, list) and result:
                        user_data = result[0]
                    
                    if user_data and isinstance(user_data, dict):
                        setattr(self, cache_key, user_data)
                        return user_data
                        
                except requests.exceptions.HTTPError as e:
                    # Try next endpoint
                    if e.response.status_code == 404:
                        continue
                    # For other errors, log but continue
                    continue
                except Exception:
                    # Try next endpoint
                    continue
            
            # If all endpoints failed, return None
            setattr(self, cache_key, None)
            return None
        
        return getattr(self, cache_key)
    
    def get_tenant_id(self) -> Optional[int]:
        """
        Get the tenant ID from various sources.
        Tries multiple methods to find the tenant ID:
        1. From stored tenant ID (extracted during authentication)
        2. From JWT token claims
        3. From user object
        4. From existing timesheets
        
        Returns
        -------
        Optional[int]
            Tenant ID if found, None otherwise
        """
        # First, try the stored tenant ID from authentication
        if self.tenant_id is not None:
            return self.tenant_id
        
        # Try to extract from JWT token if we have one
        if self.access_token:
            try:
                import base64
                import json
                token_parts = self.access_token.split(".")
                if len(token_parts) >= 2:
                    payload = token_parts[1]
                    payload += "=" * (4 - len(payload) % 4)
                    decoded = base64.urlsafe_b64decode(payload)
                    token_data = json.loads(decoded)
                    tenant_id_raw = (
                        token_data.get("tenantId") or
                        token_data.get("tid") or
                        token_data.get("tenant_id") or
                        token_data.get("http://schemas.aspnetboilerplate.com/identity/claims/tenantId") or
                        token_data.get("http://schemas.microsoft.com/identity/claims/tenantid")
                    )
                    if tenant_id_raw:
                        # Convert to integer if it's a string
                        try:
                            tenant_id = int(tenant_id_raw) if isinstance(tenant_id_raw, str) else tenant_id_raw
                        except (ValueError, TypeError):
                            tenant_id = tenant_id_raw
                        self.tenant_id = tenant_id
                        return tenant_id
            except Exception:
                pass
        
        # Try to get from user object
        if self.authenticated_user_id:
            user_obj = self._get_user_by_id(self.authenticated_user_id)
            if user_obj and user_obj.get("tenantId") is not None:
                self.tenant_id = user_obj.get("tenantId")
                return self.tenant_id
        
        # Try to get from existing timesheets
        existing_timesheets = self._get_existing_timesheets(limit=1)
        if existing_timesheets:
            # Check user object in timesheet
            user_obj = existing_timesheets[0].get("user")
            if isinstance(user_obj, dict) and user_obj.get("tenantId") is not None:
                self.tenant_id = user_obj.get("tenantId")
                return self.tenant_id
            # Check project object in timesheet
            project_obj = existing_timesheets[0].get("project")
            if isinstance(project_obj, dict) and project_obj.get("tenantId") is not None:
                self.tenant_id = project_obj.get("tenantId")
                return self.tenant_id
        
        return None
        
    def _get_existing_timesheets(self, limit: int = 5, user_id: Optional[int] = None) -> List[Dict]:
        """
        Get existing timesheet entries to see the format of user and project names.
        
        Parameters
        ----------
        limit : int
            Maximum number of timesheets to retrieve
        user_id : Optional[int]
            Filter by specific user ID if provided
            
        Returns
        -------
        List[Dict]
            List of timesheet dictionaries
        """
        cache_key = f"_existing_timesheets_cache_{user_id or 'all'}"
        if not hasattr(self, cache_key):
            endpoint = f"{self.base_url}/api/services/app/TimeSheet/GetTimeSheets"
            params = {"maxResultCount": limit}
            if user_id:
                params["userId"] = user_id
            
            try:
                response = requests.get(
                    endpoint,
                    headers=self._headers(),
                    params=params,
                    timeout=30
                )
                response.raise_for_status()
                result = response.json()
                
                # Handle ABP response format
                timesheets = []
                if isinstance(result, dict):
                    if result.get("__abp") and "result" in result:
                        result_data = result["result"]
                        if isinstance(result_data, dict) and "items" in result_data:
                            timesheets = result_data["items"]
                        elif isinstance(result_data, list):
                            timesheets = result_data
                    elif "items" in result:
                        timesheets = result["items"]
                elif isinstance(result, list):
                    timesheets = result
                
                setattr(self, cache_key, timesheets)
                return timesheets
                
            except Exception:
                setattr(self, cache_key, [])
                return []
        
        return getattr(self, cache_key)
    
    def get_timesheets_external(self, user_id: Optional[int] = None, limit: int = 1000) -> List[Dict]:
        """
        Get timesheets using the GetTimesheetsExternal endpoint.
        This endpoint may provide different or additional fields compared to GetTimeSheets.
        
        Parameters
        ----------
        user_id : Optional[int]
            Filter by specific user ID if provided (defaults to authenticated user)
        limit : int
            Maximum number of timesheets to retrieve (default: 1000, max: 1000)
            
        Returns
        -------
        List[Dict]
            List of timesheet dictionaries with all available parameters
        """
        # Ensure limit is within valid range (1-1000)
        limit = max(1, min(1000, limit))
        
        endpoint = f"{self.base_url}/api/services/app/TimeSheet/GetTimesheetsExternal"
        params = {"maxResultCount": limit}
        
        # Use authenticated user ID if not provided
        if user_id is None:
            user_id = self.authenticated_user_id
        
        if user_id:
            params["userId"] = user_id
        
        try:
            response = requests.get(
                endpoint,
                headers=self._headers(),
                params=params,
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            
            # Handle ABP response format
            timesheets = []
            if isinstance(result, dict):
                if result.get("__abp") and "result" in result:
                    result_data = result["result"]
                    if isinstance(result_data, dict) and "items" in result_data:
                        timesheets = result_data["items"]
                    elif isinstance(result_data, list):
                        timesheets = result_data
                elif "items" in result:
                    timesheets = result["items"]
                elif "result" in result:
                    # Sometimes result is directly the list
                    if isinstance(result["result"], list):
                        timesheets = result["result"]
            elif isinstance(result, list):
                timesheets = result
            
            return timesheets
            
        except requests.exceptions.HTTPError as e:
            print(f"Error fetching timesheets: {e.response.status_code}")
            try:
                error_detail = e.response.json()
                print(f"Error details: {error_detail}")
            except:
                print(f"Error text: {e.response.text}")
            return []
        except Exception as e:
            print(f"Error fetching timesheets: {e}")
            return []
    
    def lookup_project_id(self, job_code: str, use_api: bool = True) -> Optional[Tuple[int, str]]:
        """
        Look up project ID and name from job code.
        First checks cache, then queries API if not found and use_api=True.
        
        Parameters
        ----------
        job_code : str
            WorkGuru job code (may match projectNo, name, or custom field)
        use_api : bool
            If True, query API if not found in cache
            
        Returns
        -------
        Optional[Tuple[int, str]]
            (project_id, project_name) if found, None otherwise
        """
        # First check cache
        if job_code in WorkGuruClient._project_mapping:
            mapping = WorkGuruClient._project_mapping[job_code]
            return (mapping["project_id"], mapping["project_name"])
        
        # If not in cache and API lookup enabled, search via API
        if use_api:
            projects = self._get_all_projects()
            
            # Search for project matching job_code
            # Check projectNo, name, and any custom fields
            for project in projects:
                if not isinstance(project, dict):
                    continue
                    
                # Check projectNo (common field for job codes)
                project_no = str(project.get("projectNo", "")).strip().upper()
                if project_no and project_no == job_code.strip().upper():
                    project_id = project.get("id")
                    project_name = project.get("name") or project.get("projectName") or ""
                    if project_id:
                        # Cache the result
                        WorkGuruClient.set_project_mapping(job_code, project_id, project_name)
                        return (project_id, project_name)
                
                # Check project name (exact match first, then partial)
                project_name = project.get("name") or project.get("projectName") or ""
                if project_name:
                    project_name_upper = project_name.strip().upper()
                    job_code_upper = job_code.strip().upper()
                    # Try exact match first
                    if project_name_upper == job_code_upper:
                        project_id = project.get("id")
                        if project_id:
                            WorkGuruClient.set_project_mapping(job_code, project_id, project_name)
                            return (project_id, project_name)
                    # Then try partial match
                    elif job_code_upper in project_name_upper:
                        project_id = project.get("id")
                        if project_id:
                            WorkGuruClient.set_project_mapping(job_code, project_id, project_name)
                            return (project_id, project_name)
        
        return None
    
    def lookup_task_id(self, task_name: str, project_id: Optional[int] = None, use_api: bool = True) -> Optional[int]:
        """
        Look up task ID from task name.
        First checks cache, then queries API if not found and use_api=True.
        
        Parameters
        ----------
        task_name : str
            WorkGuru task name
        project_id : Optional[int]
            If provided, only search tasks for this project (more efficient)
        use_api : bool
            If True, query API if not found in cache
            
        Returns
        -------
        Optional[int]
            task_id if found, None otherwise
        """
        # First check cache
        if task_name in WorkGuruClient._task_mapping:
            return WorkGuruClient._task_mapping[task_name]["task_id"]
        
        # If not in cache and API lookup enabled, search via API
        if use_api:
            if project_id:
                # Search only in the specific project (more efficient)
                tasks = self._get_tasks_by_project(project_id)
            else:
                # Search across all projects (less efficient, but works if project_id unknown)
                # Get all projects first
                projects = self._get_all_projects()
                tasks = []
                for project in projects:
                    proj_id = project.get("id")
                    if proj_id:
                        tasks.extend(self._get_tasks_by_project(proj_id))
            
            # Search for task matching task_name
            for task in tasks:
                task_display_name = task.get("name", task.get("taskName", ""))
                if task_display_name and task_name.strip().upper() == task_display_name.strip().upper():
                    task_id = task.get("id")
                    if task_id:
                        # Cache the result
                        WorkGuruClient.set_task_mapping(task_name, task_id)
                        return task_id
        
        return None
    
    def create_timesheet_entry(
        self,
        project_id: int,
        task_id: int,
        user_name: str,
        project_name: str,
        date: str,
        hours: float,
        description: str = "",
        start_hour: int = 9
    ) -> Dict:
        """
        Create a timesheet entry in WorkGuru.

        Parameters
        ----------
        project_id : int
            WorkGuru project ID (integer)
        task_id : int
            WorkGuru task ID (integer)
        user_name : str
            User's full name (must match WorkGuru database for authenticated userId)
        project_name : str
            Project name (must match WorkGuru database for projectId)
        date : str
            Date in YYYY-MM-DD format (e.g., "2026-01-19")
        hours : float
            Number of hours worked
        description : str
            Optional description/notes
        start_hour : int
            Default start hour (default: 9 AM)

        Returns
        -------
        Dict
            Response from WorkGuru API (typically includes created entry ID)

        Raises
        ------
        requests.exceptions.HTTPError
            If API request fails (4xx, 5xx status codes)
        requests.exceptions.RequestException
            If network or other request error occurs
        ValueError
            If authenticated userId is not available or date/hours are invalid
        """
        # Use authenticated userId from auth response
        if not self.authenticated_user_id:
            raise ValueError("Authenticated userId not available. Re-authenticate.")
        
        # Auto-fetch exact user name - prioritize in this order:
        # 1. Existing timesheets with same userId (most reliable)
        # 2. Config value (user-provided exact format)
        # 3. Token claims (if available)
        # 4. API lookup (fallback)
        exact_user_name = user_name
        try:
            # Check existing timesheets to see the exact format used
            existing_timesheets = self._get_existing_timesheets(limit=10)
            if existing_timesheets:
                # Find a timesheet with the same userId to see exact user name format
                for ts in existing_timesheets:
                    if ts.get("userId") == self.authenticated_user_id:
                        ts_user = ts.get("user", user_name)
                        # Handle if user is None, dict, or string
                        if ts_user is None:
                            exact_user_name = user_name  # Keep provided value if None
                        elif isinstance(ts_user, dict):
                            exact_user_name = ts_user.get("name") or ts_user.get("fullName") or user_name
                        else:
                            exact_user_name = str(ts_user) if ts_user else user_name
                        break
        except Exception:
            pass
        
        # If we didn't find it in existing timesheets, try other sources
        if exact_user_name == user_name:
            if self.config.WORKGURU_USER_NAME:
                # Use configured user name as it's likely the exact format needed
                exact_user_name = self.config.WORKGURU_USER_NAME
            elif self.authenticated_user_name:
                # Use name from token if available
                exact_user_name = self.authenticated_user_name
            else:
                # Try to get from API if config not set
                try:
                    user_data = self._get_user_by_id(self.authenticated_user_id)
                    if user_data:
                        name_part = user_data.get("name", "").strip()
                        surname_part = user_data.get("surname", "").strip()
                        
                        # Check if name looks like an API key (long alphanumeric)
                        if name_part and (len(name_part) > 30 or not any(c.isalpha() for c in name_part[:5])):
                            # Name looks like API key, don't use it
                            exact_user_name = user_name
                        elif name_part and surname_part:
                            exact_user_name = f"{name_part} {surname_part}".strip()
                        elif name_part and len(name_part) < 30:
                            exact_user_name = name_part
                        else:
                            exact_user_name = user_name
                except Exception:
                    pass
        
        # Auto-fetch exact project name - check existing timesheets first for format
        exact_project_name = project_name
        try:
            # Check existing timesheets to see the exact format used
            # Try with our userId first
            existing_timesheets = self._get_existing_timesheets(limit=10, user_id=self.authenticated_user_id)
            if not existing_timesheets:
                existing_timesheets = self._get_existing_timesheets(limit=10)
            
            if existing_timesheets:
                # Find a timesheet with the same projectId to see exact project name format
                for ts in existing_timesheets:
                    if ts.get("projectId") == project_id:
                        ts_project = ts.get("project", project_name)
                        # Handle if project is a dict (from GetTimeSheetById) or string (from GetTimeSheets)
                        if isinstance(ts_project, dict):
                            exact_project_name = ts_project.get("projectName") or ts_project.get("name") or project_name
                        else:
                            exact_project_name = str(ts_project) if ts_project else project_name
                        break
        except Exception:
            pass
        
        # If we didn't find it in existing timesheets, fetch from API
        if exact_project_name == project_name:
            try:
                project_endpoint = f"{self.base_url}/api/services/app/Project/GetProjectById?id={project_id}"
                project_response = requests.get(
                    project_endpoint,
                    headers=self._headers(),
                    timeout=30
                )
                project_response.raise_for_status()
                project_data = project_response.json()
                
                # Extract exact project name from response
                if isinstance(project_data, dict) and project_data.get("__abp") and "result" in project_data:
                    project_details = project_data["result"]
                else:
                    project_details = project_data
                
                # Try different field names for project name (prioritize "name" field)
                exact_project_name = (
                    project_details.get("name") or
                    project_details.get("projectName") or
                    project_details.get("title") or
                    project_name
                )
                
                # Ensure we have a valid project name
                if not exact_project_name or not exact_project_name.strip():
                    exact_project_name = project_name
            except Exception as e:
                # If project lookup fails, use provided project_name
                pass
        
        # Convert date + hours to startTime and finishTime
        try:
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_time = date_obj.replace(hour=start_hour, minute=0, second=0)
            finish_time = start_time + timedelta(hours=hours)
            
            start_time_iso = start_time.strftime("%Y-%m-%dT%H:%M:%SZ")
            finish_time_iso = finish_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid date or hours: {date}, {hours}") from e
        
        # Construct payload matching the working structure from test
        # Both userId/user and projectId/project are required
        # Use exact names fetched from existing timesheets to ensure validation passes
        # Always convert to strings - WorkGuru validation is strict about exact string matching
        payload_user = str(exact_user_name) if exact_user_name else ""
        payload_project = str(exact_project_name) if exact_project_name else ""
        
        payload = {
            "userId": self.authenticated_user_id,
            "user": payload_user,
            "projectId": project_id,
            "project": payload_project,
            "taskId": task_id,
            "startTime": start_time_iso,
            "finishTime": finish_time_iso,
            "note": description if description else ""
        }
        
        # Debug: Print payload for troubleshooting (only in test mode or if DEBUG env var set)
        import os
        if os.getenv("DEBUG_WORKGURU", "").lower() in ("1", "true", "yes"):
            print(f"DEBUG: Payload being sent:")
            print(f"  userId: {payload['userId']} (type: {type(payload['userId'])})")
            print(f"  user: '{payload['user']}' (length: {len(payload['user'])})")
            print(f"  projectId: {payload['projectId']} (type: {type(payload['projectId'])})")
            print(f"  project: '{payload['project']}' (length: {len(payload['project'])})")
            print(f"  taskId: {payload['taskId']} (type: {type(payload['taskId'])})")
            print(f"  startTime: {payload['startTime']}")
            print(f"  finishTime: {payload['finishTime']}")
            print(f"  note: '{payload.get('note', '')}'")

        endpoint = f"{self.base_url}/api/services/app/TimeSheet/AddOrUpdateTimeSheet"
 
        try:
            response = requests.post(
                endpoint,
                headers=self._headers(),
                json=payload,
                timeout=30
            )

            response.raise_for_status()
            result = response.json()
            
            # Handle ABP response format (extract result if wrapped)
            final_result = result
            if isinstance(result, dict) and result.get("__abp") and "result" in result:
                final_result = result["result"]
            
            # Extract timesheet ID from response for verification
            # The ID might be in different fields depending on response structure
            timesheet_id = None
            if isinstance(final_result, dict):
                timesheet_id = (
                    final_result.get("id") or
                    final_result.get("timesheetId") or
                    final_result.get("timeSheetId") or
                    final_result.get("result")  # Sometimes nested
                )
            elif isinstance(final_result, (int, str)):
                timesheet_id = final_result
            
            # Add timesheet ID to result if found
            if timesheet_id and isinstance(final_result, dict):
                final_result["_timesheet_id"] = timesheet_id
                final_result["_view_url"] = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
            
            return final_result

        except requests.exceptions.HTTPError as e:
            error_detail = ""
            try:
                error_detail = e.response.json()
            except (ValueError, AttributeError):
                error_detail = e.response.text if hasattr(e, 'response') else str(e)

            raise requests.exceptions.HTTPError(
                f"WorkGuru API error: {e.response.status_code} - {error_detail}",
                response=e.response
            ) from e
    
    def _create_timesheet_direct(
        self,
        project_id: int,
        task_id: int,
        date: str,
        hours: float,
        description: str = "",
        start_hour: int = 9,
        include_user_project: bool = True
    ) -> Dict:
        """
        Internal method to create timesheet with optional user/project fields.
        Used for testing different payload variations.
        """
        if not self.authenticated_user_id:
            raise ValueError("Authenticated userId not available. Re-authenticate.")
        
        # Convert date + hours to startTime and finishTime
        try:
            date_obj = datetime.strptime(date, "%Y-%m-%d")
            start_time = date_obj.replace(hour=start_hour, minute=0, second=0)
            finish_time = start_time + timedelta(hours=hours)
            
            start_time_iso = start_time.strftime("%Y-%m-%dT%H:%M:%SZ")
            finish_time_iso = finish_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, TypeError) as e:
            raise ValueError(f"Invalid date or hours: {date}, {hours}") from e
        
        # Build minimal payload
        payload = {
            "userId": self.authenticated_user_id,
            "projectId": project_id,
            "taskId": task_id,
            "startTime": start_time_iso,
            "finishTime": finish_time_iso,
            "note": description if description else ""
        }
        
        # Optionally include user and project fields
        if include_user_project:
            # Try to get from existing timesheets
            try:
                existing_timesheets = self._get_existing_timesheets(limit=5, user_id=self.authenticated_user_id)
                if existing_timesheets:
                    ref_user = existing_timesheets[0].get("user")
                    if ref_user is not None:
                        payload["user"] = str(ref_user) if ref_user else ""
                else:
                    if self.config.WORKGURU_USER_NAME:
                        payload["user"] = self.config.WORKGURU_USER_NAME
                
                # Get project name
                existing_timesheets = self._get_existing_timesheets(limit=5)
                for ts in existing_timesheets:
                    if ts.get("projectId") == project_id:
                        ref_project = ts.get("project")
                        if isinstance(ref_project, dict):
                            payload["project"] = ref_project.get("projectName") or ref_project.get("name") or ""
                        else:
                            payload["project"] = str(ref_project) if ref_project else ""
                        break
            except Exception:
                pass
        
        endpoint = f"{self.base_url}/api/services/app/TimeSheet/AddOrUpdateTimeSheet"
        
        try:
            response = requests.post(
                endpoint,
                headers=self._headers(),
                json=payload,
                timeout=30
            )
            
            response.raise_for_status()
            result = response.json()
            
            # Handle ABP response format
            final_result = result
            if isinstance(result, dict) and result.get("__abp") and "result" in result:
                final_result = result["result"]
            
            # Extract timesheet ID
            timesheet_id = None
            if isinstance(final_result, dict):
                timesheet_id = (
                    final_result.get("id") or
                    final_result.get("timesheetId") or
                    final_result.get("timeSheetId") or
                    final_result.get("result")
                )
            elif isinstance(final_result, (int, str)):
                timesheet_id = final_result
            
            if timesheet_id and isinstance(final_result, dict):
                final_result["_timesheet_id"] = timesheet_id
                final_result["_view_url"] = f"https://app.workguru.io/App/Timesheets/EditTimeSheet/{timesheet_id}"
            
            return final_result
            
        except requests.exceptions.HTTPError as e:
            error_detail = ""
            try:
                error_detail = e.response.json()
            except (ValueError, AttributeError):
                error_detail = e.response.text if hasattr(e, 'response') else str(e)
            
            raise requests.exceptions.HTTPError(
                f"WorkGuru API error: {e.response.status_code} - {error_detail}",
                response=e.response
            ) from e
    
    def create_timesheet_entry_from_codes(
        self,
        job_code: str,
        task: str,
        user_name: str,
        date: str,
        hours: float,
        description: str = "",
        start_hour: int = 9,
        use_api_lookup: bool = True
    ) -> Dict:
        """
        Create a timesheet entry using job_code and task name (strings).
        This method looks up the project_id and task_id from cache or API.
        
        Parameters
        ----------
        job_code : str
            WorkGuru job code (e.g., "057")
        task : str
            WorkGuru task name (e.g., "Hacedor de cosas")
        user_name : str
            User's full name (must match WorkGuru database)
        date : str
            Date in YYYY-MM-DD format (e.g., "2026-01-19")
        hours : float
            Number of hours worked
        description : str
            Optional description/notes
        start_hour : int
            Default start hour (default: 9 AM)
        use_api_lookup : bool
            If True, query WorkGuru API to find project/task if not in cache
            
        Returns
        -------
        Dict
            Response from WorkGuru API
            
        Raises
        ------
        ValueError
            If job_code or task mapping is not found (even after API lookup)
        """
        # Look up project_id and project_name from job_code
        project_info = self.lookup_project_id(job_code, use_api=use_api_lookup)
        if not project_info:
            raise ValueError(
                f"Project not found for job_code: '{job_code}'. "
                f"Please verify the job code exists in WorkGuru or configure the mapping using set_project_mapping()."
            )
        
        project_id, project_name = project_info
        
        # Look up task_id from task name (pass project_id for more efficient search)
        task_id = self.lookup_task_id(task, project_id=project_id, use_api=use_api_lookup)
        if not task_id:
            raise ValueError(
                f"Task '{task}' not found for project '{project_name}' (ID: {project_id}). "
                f"Please verify the task name exists in WorkGuru or configure the mapping using set_task_mapping()."
            )
        
        # Call the main create_timesheet_entry method
        return self.create_timesheet_entry(
            project_id=project_id,
            task_id=task_id,
            user_name=user_name,
            project_name=project_name,
            date=date,
            hours=hours,
            description=description,
            start_hour=start_hour
        )
    
    @classmethod
    def set_project_mapping(cls, job_code: str, project_id: int, project_name: str) -> None:
        """
        Set mapping for a job_code to project_id and project_name.
        
        Parameters
        ----------
        job_code : str
            Job code from Outlook meeting subject
        project_id : int
            WorkGuru project ID
        project_name : str
            WorkGuru project name (must match exactly in database)
        """
        cls._project_mapping[job_code] = {
            "project_id": project_id,
            "project_name": project_name
        }
    
    @classmethod
    def set_task_mapping(cls, task_name: str, task_id: int) -> None:
        """
        Set mapping for a task name to task_id.
        
        Parameters
        ----------
        task_name : str
            Task name from Outlook meeting subject
        task_id : int
            WorkGuru task ID
        """
        cls._task_mapping[task_name] = {"task_id": task_id}
