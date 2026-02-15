"""
Flask Web Admin Interface for nanobot.

This module provides a REST API and web UI for managing nanobot.
"""

import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from functools import wraps

from flask import Flask, render_template, jsonify, request
from loguru import logger

# Initialize Flask app
app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "nanobot-admin-secret")

# Add logger
logger.add("web_admin.log", rotation="10 MB", retention="7 days")

# Global state
_config = None
_session_manager = None
_channel_manager = None
_loop = None
_provider = None
_agent_loop = None


def get_event_loop():
    """Get or create an event loop for async operations."""
    global _loop
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    return _loop


def async_helper(f):
    """Decorator to help run async functions in Flask."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        loop = get_event_loop()
        return loop.run_until_complete(f(*args, **kwargs))
    return wrapper


def load_nanobot_config():
    """Load nanobot configuration."""
    global _config
    if _config is None:
        try:
            from nanobot.config.loader import load_config, get_config_path
            _config = load_config()
            logger.info(f"Loaded config from {get_config_path()}")
        except Exception as e:
            logger.warning(f"Could not load config: {e}")
            from nanobot.config.schema import Config
            _config = Config()
    return _config


def get_session_manager():
    """Get or create session manager."""
    global _session_manager
    if _session_manager is None:
        try:
            from nanobot.session.manager import SessionManager
            from nanobot.utils.helpers import get_data_path
            workspace = get_data_path()
            _session_manager = SessionManager(workspace)
            logger.info("Session manager initialized")
        except Exception as e:
            logger.error(f"Failed to initialize session manager: {e}")
            return None
    return _session_manager


def get_provider():
    """Get or create LLM provider."""
    global _provider
    if _provider is None:
        try:
            config = load_nanobot_config()
            if not config:
                return None

            # Check for API key
            p = config.get_provider()
            model = config.agents.defaults.model
            if not (p and p.api_key):
                logger.warning("No API key configured")
                return None

            # Create LiteLLMProvider like CLI does
            from nanobot.providers.litellm_provider import LiteLLMProvider
            _provider = LiteLLMProvider(
                api_key=p.api_key if p else None,
                api_base=config.get_api_base(),
                default_model=model,
                extra_headers=p.extra_headers if p else None,
                provider_name=config.get_provider_name(),
            )
            logger.info(f"Provider initialized: {config.get_provider_name()}")
        except Exception as e:
            logger.error(f"Failed to initialize provider: {e}")
            import traceback
            traceback.print_exc()
            return None
    return _provider


def get_agent_loop():
    """Get or create AgentLoop instance with full tool support."""
    global _agent_loop
    if _agent_loop is None:
        try:
            config = load_nanobot_config()
            provider = get_provider()

            if not config or not provider:
                logger.warning("Cannot create agent loop: missing config or provider")
                return None

            from nanobot.agent.loop import AgentLoop
            from nanobot.bus.queue import MessageBus
            from nanobot.session.manager import SessionManager
            from nanobot.utils.helpers import get_data_path

            bus = MessageBus()
            workspace = get_data_path()
            session_mgr = SessionManager(workspace)

            _agent_loop = AgentLoop(
                bus=bus,
                provider=provider,
                workspace=workspace,
                model=config.agents.defaults.model,
                temperature=config.agents.defaults.temperature,
                max_tokens=config.agents.defaults.max_tokens,
                memory_window=config.agents.defaults.memory_window,
                exec_config=config.tools.exec if config.tools else None,
                restrict_to_workspace=config.tools.restrict_to_workspace if config.tools else False,
                session_manager=session_mgr,
            )
            logger.info("AgentLoop initialized with tools")
        except Exception as e:
            logger.error(f"Failed to initialize agent loop: {e}")
            import traceback
            traceback.print_exc()
            return None
    return _agent_loop


# ========== API Routes ==========

@app.route("/")
def index():
    """Main dashboard page."""
    return render_template("index.html")


@app.route("/sessions")
def sessions_page():
    """Sessions management page."""
    return render_template("sessions.html")


@app.route("/config")
def config_page():
    """Configuration page."""
    return render_template("config.html")


@app.route("/channels")
def channels_page():
    """Channels status page."""
    return render_template("channels.html")


@app.route("/chat")
def chat_page():
    """Chat page."""
    return render_template("chat.html")


# ========== API Endpoints ==========

@app.route("/api/status")
def api_status():
    """Get overall system status."""
    load_nanobot_config()
    session_mgr = get_session_manager()

    sessions = []
    if session_mgr:
        try:
            sessions = session_mgr.list_sessions()
        except Exception as e:
            logger.warning(f"Failed to list sessions: {e}")

    return jsonify({
        "status": "running",
        "version": "0.1.3",
        "config_loaded": _config is not None,
        "sessions_count": len(sessions),
        "enabled_channels": list(_config.channels.model_dump(exclude_none=True).keys()) if _config else [],
        "timestamp": datetime.now().isoformat()
    })


@app.route("/api/sessions")
def api_sessions():
    """List all sessions."""
    session_mgr = get_session_manager()
    if not session_mgr:
        return jsonify({"error": "Session manager not available"}), 500

    try:
        sessions = session_mgr.list_sessions()
        return jsonify({
            "sessions": sessions,
            "count": len(sessions)
        })
    except Exception as e:
        logger.error(f"Failed to list sessions: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/sessions/<path:key>")
def api_session_detail(key):
    """Get details of a specific session."""
    session_mgr = get_session_manager()
    if not session_mgr:
        return jsonify({"error": "Session manager not available"}), 500

    try:
        # Convert key back to session format
        session_key = key.replace("_", ":")
        session = session_mgr.get_or_create(session_key)

        messages = []
        for msg in session.messages[-100:]:  # Last 100 messages
            messages.append({
                "role": msg.get("role"),
                "content": msg.get("content", "")[:500],  # Truncate long content
                "timestamp": msg.get("timestamp")
            })

        return jsonify({
            "key": session.key,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "message_count": len(session.messages),
            "messages": messages
        })
    except Exception as e:
        logger.error(f"Failed to get session: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/sessions/<path:key>", methods=["DELETE"])
def api_session_delete(key):
    """Delete a session."""
    session_mgr = get_session_manager()
    if not session_mgr:
        return jsonify({"error": "Session manager not available"}), 500

    try:
        session_key = key.replace("_", ":")
        session = session_mgr.get_or_create(session_key)
        session.clear()
        session_mgr.save(session)

        return jsonify({"success": True, "message": f"Session {key} cleared"})
    except Exception as e:
        logger.error(f"Failed to delete session: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/config")
def api_config():
    """Get current configuration."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        config_dict = _config.model_dump(mode="json", exclude_none=True)
        # Mask sensitive fields
        if "providers" in config_dict:
            for provider in config_dict["providers"].values():
                if "api_key" in provider and provider["api_key"]:
                    provider["api_key"] = "***" + provider["api_key"][-4:] if len(provider.get("api_key", "")) > 4 else "****"

        return jsonify(config_dict)
    except Exception as e:
        logger.error(f"Failed to get config: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/config/save", methods=["POST"])
def api_config_save():
    """Save configuration."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        data = request.get_json()
        from nanobot.config.loader import convert_keys
        data = convert_keys(data)

        # Update config
        from nanobot.config.schema import Config
        _config = Config.model_validate(data)

        from nanobot.config.loader import save_config
        save_config(_config)

        logger.info("Configuration saved successfully")
        return jsonify({"success": True, "message": "Configuration saved"})
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/channels")
def api_channels():
    """Get channel status."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        channel_configs = _config.channels.model_dump(exclude_none=True)

        # Get status for each channel
        statuses = {}
        for name, config in channel_configs.items():
            statuses[name] = {
                "enabled": config.get("enabled", False),
                "configured": bool(config),
                "status": "configured" if config.get("enabled") else "disabled"
            }

        return jsonify({
            "channels": statuses,
            "count": len(statuses)
        })
    except Exception as e:
        logger.error(f"Failed to get channels: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/agents")
def api_agents():
    """Get agent configuration."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        agents = _config.agents.model_dump(exclude_none=True) if _config.agents else {}
        return jsonify({
            "agents": agents,
            "count": len(agents)
        })
    except Exception as e:
        logger.error(f"Failed to get agents: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/providers")
def api_providers():
    """Get provider configuration."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        providers = _config.providers.model_dump(exclude_none=True) if _config.providers else {}

        # Mask API keys
        for name, provider in providers.items():
            if "api_key" in provider and provider["api_key"]:
                key = provider["api_key"]
                provider["api_key"] = "***" + key[-4:] if len(key) > 4 else "****"

        return jsonify({
            "providers": providers,
            "count": len(providers)
        })
    except Exception as e:
        logger.error(f"Failed to get providers: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/tools")
def api_tools():
    """Get tools configuration."""
    load_nanobot_config()
    if not _config:
        return jsonify({"error": "Config not available"}), 500

    try:
        tools = _config.tools.model_dump(exclude_none=True) if _config.tools else {}
        return jsonify({
            "tools": tools,
            "count": len(tools)
        })
    except Exception as e:
        logger.error(f"Failed to get tools: {e}")
        return jsonify({"error": str(e)}), 500


# ========== Chat API ==========

@app.route("/api/chat", methods=["POST"])
def api_chat():
    """Send a message to the agent and get response with full tool support."""
    agent_loop = get_agent_loop()
    if not agent_loop:
        return jsonify({"error": "Cannot initialize agent. Please check your config."}), 500

    try:
        data = request.get_json()
        message = data.get("message", "").strip()
        session_key = data.get("session", "web:chat")

        if not message:
            return jsonify({"error": "Message cannot be empty"}), 400

        # Use AgentLoop's process_direct for full agent functionality
        import asyncio
        loop = get_event_loop()

        async def chat():
            response = await agent_loop.process_direct(
                content=message,
                session_key=session_key,
                channel="web",
                chat_id="chat"
            )
            return response

        response = loop.run_until_complete(chat())

        return jsonify({
            "response": response,
            "session": session_key
        })

    except Exception as e:
        logger.error(f"Chat error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/api/chat/history")
def api_chat_history():
    """Get chat history."""
    session_key = request.args.get("session", "web:chat")

    session_mgr = get_session_manager()
    if not session_mgr:
        return jsonify({"error": "Session manager not available"}), 500

    try:
        session = session_mgr.get_or_create(session_key)
        messages = []

        for msg in session.messages[-50:]:
            messages.append({
                "role": msg.get("role"),
                "content": msg.get("content"),
                "timestamp": msg.get("timestamp")
            })

        return jsonify({
            "session": session_key,
            "messages": messages
        })
    except Exception as e:
        logger.error(f"Failed to get chat history: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/chat/clear", methods=["POST"])
def api_chat_clear():
    """Clear chat history."""
    session_key = request.args.get("session", "web:chat")

    session_mgr = get_session_manager()
    if not session_mgr:
        return jsonify({"error": "Session manager not available"}), 500

    try:
        session = session_mgr.get_or_create(session_key)
        session.clear()
        session_mgr.save(session)

        return jsonify({"success": True})
    except Exception as e:
        logger.error(f"Failed to clear chat: {e}")
        return jsonify({"error": str(e)}), 500


# ========== Error Handlers ==========

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Not found"}), 404


@app.errorhandler(500)
def server_error(e):
    logger.error(f"Server error: {e}")
    return jsonify({"error": "Internal server error"}), 500


# ========== Main ==========

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("DEBUG", "false").lower() == "true"

    logger.info(f"Starting nanobot admin interface on port {port}")
    app.run(host="0.0.0.0", port=port, debug=debug)
