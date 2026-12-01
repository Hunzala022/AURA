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
        # Air-gapped: no external telemetry. Tool execution is audited by the
        # pipeline, not by a remote tracing SDK.
        if self.agent == 'proactive_companion':
            import json
            from core.proactive_companion import ProactiveCompanion, get_active_companion, set_active_companion
            comp = get_active_companion()
            if comp is None:
                comp = ProactiveCompanion()
                set_active_companion(comp)
            if name == 'add_reminder':
                item = comp.add_reminder(
                    parameters['message'],
                    delay_seconds=parameters.get('delay_seconds', 60.0),
                    due_at=parameters.get('due_at'),
                )
                return True, json.dumps(item, ensure_ascii=False)
            if name == 'list_reminders':
                return True, json.dumps(comp.list_reminders(), ensure_ascii=False)
            if name == 'cancel_reminder':
                ok = comp.cancel_reminder(parameters['reminder_id'])
                return ok, ('Reminder cancelled.' if ok else f"Reminder '{parameters['reminder_id']}' not found.")
            raise KeyError(f'Unknown proactive_companion tool: {name}')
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
add('os_agent','open_application','app_name',window_title=(str,''))
add('os_agent','type_in_window','window_title text')
add('os_agent','read_ui_tree','window_title',max_nodes=(int|None,None),max_depth=(int|None,None))
add('os_agent','click_ui_element','window_title expected_element',element_name=(str,''),element_index=(int|None,None))
add('os_agent','click_at_coordinates','x y',button=(str,'left'))
add('os_agent','verify_window','window_title',expected_text=(str,''))
add('browser_agent', 'open_url', 'url')
add('browser_agent', 'open_browser', 'app_name')
add('browser_agent', 'focus_browser_tab', 'tab_query', browser=(str, 'Chrome'))
add('browser_agent','navigate_and_read','url')
add('browser_agent','browser_click','url selector expected_selector')
add('browser_agent','browser_fill','url selector',text=(str,...))
add('browser_agent','browser_scroll','',url=(str | None,None),direction=(str,'down'),pixels=(int,650))
add('browser_agent','send_web_message','app_name contact text',recipient_control_name=(str | None,None),search_bar_name=(str | None,None),message_box_name=(str | None,None))
# Fix 6: register the browser agent's real search + accessibility tools so the
# planner can select them (previously only reachable behind research_web fallback).
add('browser_agent','web_search','query',site=(str | None,None),max_results=(int,8))
add('browser_agent','get_accessibility_snapshot','url',max_chars=(int,6000))
add('browser_agent','dismiss_consent_overlay','',url=(str | None,None))
add('comm_agent','send_message','app_name contact text recipient_control_name',search_bar_name=(Text,'Search'),message_box_name=(Text,'Type a message'))
add('comm_agent','read_latest_message','app_name')
add('research_agent','search_files_by_name','directory pattern')
add('research_agent','search_files_by_content','directory query',extension=(str,'*'))
add('research_agent','research_web','query',site=(str,None),max_sources=(int,8))
add('research_agent','fetch_source','url',max_chars=(int,4000))
add('vision_agent','vision_locate_element','window_title element_description')
add('vision_agent','capture_screenshot','output_path')
add('os_agent','system_status','')
add('proactive_companion','add_reminder','message',delay_seconds=(int|float,60),due_at=(float|str|None,None))
add('proactive_companion','list_reminders','')
add('proactive_companion','cancel_reminder','reminder_id')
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
    NOTES = {
        'search_files_by_name': ' // filename/glob match like report.pdf, *.py',
        'search_files_by_content': ' // text INSIDE files, e.g. query="ProactiveCompanion"',
        'system_status': ' // local model/hardware status (deep-tier RAM gate)',
    }
    for name,tool in TOOLS.items():
        signature=', '.join(k+('' if v.is_required() else '?') for k,v in tool.parameters.model_fields.items())
        rows.append(f'- {tool.agent}: {name}({signature}){NOTES.get(name, "")}')
    return '\n'.join(rows)
