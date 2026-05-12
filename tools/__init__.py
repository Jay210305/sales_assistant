import json
from pathlib import Path

# Public API: TOOL_DEFINITIONS and execute_tool
data_tools = viz_tools = web_tools = comms_tools = None
try:
    from . import data_tools as _data_tools
    data_tools = _data_tools
except Exception:
    data_tools = None
try:
    from . import viz_tools as _viz_tools
    viz_tools = _viz_tools
except Exception:
    viz_tools = None
try:
    from . import web_tools as _web_tools
    web_tools = _web_tools
except Exception:
    web_tools = None
try:
    from . import comms_tools as _comms_tools
    comms_tools = _comms_tools
except Exception:
    comms_tools = None

TOOL_DEFINITIONS = []
if data_tools and hasattr(data_tools, 'TOOLS'):
    TOOL_DEFINITIONS.extend(data_tools.TOOLS)
if viz_tools and hasattr(viz_tools, 'TOOLS'):
    TOOL_DEFINITIONS.extend(viz_tools.TOOLS)
if web_tools and hasattr(web_tools, 'TOOLS'):
    TOOL_DEFINITIONS.extend(web_tools.TOOLS)
if comms_tools and hasattr(comms_tools, 'TOOLS'):
    TOOL_DEFINITIONS.extend(comms_tools.TOOLS)


def execute_tool(name: str, args: dict, df=None) -> str:
    try:
        # data tools
        if data_tools and name in getattr(data_tools, 'FN_MAP', {}):
            fn = data_tools.FN_MAP[name]
            try:
                return fn(args, df)
            except TypeError:
                return fn(args)

        # viz tools
        if viz_tools and name in getattr(viz_tools, 'FN_MAP', {}):
            return viz_tools.FN_MAP[name](args, df)

        # web
        if web_tools and name in getattr(web_tools, 'FN_MAP', {}):
            return web_tools.FN_MAP[name](args)

        # comms
        if comms_tools and name in getattr(comms_tools, 'FN_MAP', {}):
            return comms_tools.FN_MAP[name](args)

        return json.dumps({"error": f"Unknown tool: {name}"})
    except Exception as e:
        return json.dumps({"error": f"Tool '{name}' raised an exception: {str(e)}"})
