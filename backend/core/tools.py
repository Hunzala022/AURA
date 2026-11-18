"""Canonical contracts; importing this catalog never opens desktop apps."""
from dataclasses import dataclass
from importlib import import_module
from typing import Annotated
from pydantic import BaseModel, ConfigDict, StringConstraints, create_model
Text = Annotated[str, StringConstraints(min_length=1)]
class Parameters(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
@dataclass(frozen=True)
class Tool:
    agent: str
    parameters: type[BaseModel]
    def execute(self, name, parameters):
        try:
            import json
            import sentry_sdk
            with sentry_sdk.start_span(
                op="gen_ai.execute_tool",
                description=f"execute_tool {name}",
            ) as span:
                span.set_data("gen_ai.operation.name", "execute_tool")
                span.set_data("gen_ai.tool.name", name)
                span.set_data("gen_ai.agent.name", self.agent)
                span.set_data("gen_ai.tool.input", json.dumps(parameters) if isinstance(parameters, dict) else str(parameters))
                res = import_module('agents.' + self.agent).TOOL_REGISTRY[name](parameters)
                try:
                    span.set_data("gen_ai.tool.output", json.dumps(res) if isinstance(res, (dict, list)) else str(res))
                except Exception:
                    pass
                return res
        except Exception:
            return import_module('agents.' + self.agent).TOOL_REGISTRY[name](parameters)
TOOLS = {}
def add(agent, name, required, **optional):
    fields = {k: (Text, ...) for k in required.split()}
    fields.update(optional)
    TOOLS[name] = Tool(agent, create_model(name + 'Parameters', __base__=Parameters, **fields))
for name in ('list_directory','read_file','delete_file','create_folder'):
    add('os_agent', name, 'path')
add('os_agent','write_file','path',content=(str,...))
for name in ('copy_file','move_file'): add('os_agent',name,'source destination')
add('os_agent','file_size','path')
add('os_agent','read_line','path number')
add('os_agent','verify_file','path',expected_content=(str | None,None))
add('os_agent','open_application','app_name window_title')
add('os_agent','type_in_window','window_title text')
add('os_agent','read_ui_tree','window_title')
add('os_agent','click_ui_element','window_title element_name expected_element')
add('os_agent','verify_window','window_title',expected_text=(str,''))
add('browser_agent', 'open_url', 'url')
add('browser_agent', 'focus_browser_tab', 'tab_query', browser=(str, 'Chrome'))
add('browser_agent','navigate_and_read','url')
add('browser_agent','browser_click','url selector expected_selector')
add('browser_agent','browser_fill','url selector',text=(str,...))
add('comm_agent','send_message','app_name contact text recipient_control_name',search_bar_name=(Text,'Search'),message_box_name=(Text,'Type a message'))
add('comm_agent','read_latest_message','app_name')
add('research_agent','search_files_by_name','directory pattern')
add('research_agent','search_files_by_content','directory query',extension=(str,'.txt'))
add('vision_agent','vision_locate_element','window_title element_description')
add('vision_agent','capture_screenshot','output_path')
AGENT_REGISTRY = {}
for name, tool in TOOLS.items():
    def dispatch(parameters, name=name, tool=tool):
        return tool.execute(name, parameters)
    AGENT_REGISTRY.setdefault(tool.agent,{})[name] = dispatch
AGENT_REGISTRY['security_agent'] = {}
def validate_parameters(name, values):
    if name not in TOOLS: raise ValueError('Unknown tool')
    parsed=TOOLS[name].parameters.model_validate(values).model_dump(exclude_none=True)
    if name=='send_message':
        contact=parsed['contact']
        if parsed['recipient_control_name'] not in (contact,contact+' (You)',contact+' (You) Message yourself'):
            raise ValueError('Recipient header must match contact exactly, optionally with a self-chat label')
    return parsed
def tool_catalog():
    rows=[]
    for name,tool in TOOLS.items():
        signature=', '.join(k+('' if v.is_required() else '?') for k,v in tool.parameters.model_fields.items())
        rows.append(f'- {tool.agent}: {name}({signature})')
    return '\n'.join(rows)
