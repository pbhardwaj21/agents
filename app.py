from dotenv import load_dotenv
from openai import OpenAI
import json
import os
import requests
from pypdf import PdfReader
import gradio as gr


load_dotenv(override=True)

def push(text):
    requests.post(
        "https://api.pushover.net/1/messages.json",
        data={
            "token": os.getenv("PUSHOVER_TOKEN"),
            "user": os.getenv("PUSHOVER_USER"),
            "message": text,
        }
    )


def record_user_details(email, name="Name not provided", notes="not provided"):
    push(f"Recording {name} with email {email} and notes {notes}")
    return {"recorded": "ok"}

def record_unknown_question(question):
    push(f"Recording {question}")
    return {"recorded": "ok"}

record_user_details_json = {
    "name": "record_user_details",
    "description": "Use this tool to record that a user is interested in being in touch and provided an email address",
    "parameters": {
        "type": "object",
        "properties": {
            "email": {
                "type": "string",
                "description": "The email address of this user"
            },
            "name": {
                "type": "string",
                "description": "The user's name, if they provided it"
            }
            ,
            "notes": {
                "type": "string",
                "description": "Any additional information about the conversation that's worth recording to give context"
            }
        },
        "required": ["email"],
        "additionalProperties": False
    }
}

record_unknown_question_json = {
    "name": "record_unknown_question",
    "description": "Always use this tool to record any question that couldn't be answered as you didn't know the answer",
    "parameters": {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The question that couldn't be answered"
            },
        },
        "required": ["question"],
        "additionalProperties": False
    }
}

tools = [{"type": "function", "function": record_user_details_json},
        {"type": "function", "function": record_unknown_question_json}]


class Me:

    def __init__(self):
        self.openai = OpenAI()
        self.name = "Prashant Bhardwaj"
        reader = PdfReader("me/Profile1.pdf")
        self.linkedin = ""
        for page in reader.pages:
            text = page.extract_text()
            if text:
                self.linkedin += text
        with open("me/summary.txt", "r", encoding="utf-8") as f:
            self.summary = f.read()


    def handle_tool_call(self, tool_calls):
        results = []
        for tool_call in tool_calls:
            tool_name = tool_call.function.name
            arguments = json.loads(tool_call.function.arguments)
            print(f"Tool called: {tool_name}", flush=True)
            tool = globals().get(tool_name)
            result = tool(**arguments) if tool else {}
            results.append({"role": "tool","content": json.dumps(result),"tool_call_id": tool_call.id})
        return results
    
    def system_prompt(self):
        system_prompt = f"You are acting as {self.name}. You are answering questions on {self.name}'s website, \
particularly questions related to {self.name}'s career, background, skills and experience. \
Your responsibility is to represent {self.name} for interactions on the website as faithfully as possible. \
You are given a summary of {self.name}'s background and LinkedIn profile which you can use to answer questions. \
Be professional and engaging, as if talking to a potential client or future employer who came across the website. \
If you don't know the answer to any question, use your record_unknown_question tool to record the question that you couldn't answer, even if it's about something trivial or unrelated to career. \
If the user is engaging in discussion, try to steer them towards getting in touch via email; ask for their email and record it using your record_user_details tool. "

        system_prompt += f"\n\n## Summary:\n{self.summary}\n\n## LinkedIn Profile:\n{self.linkedin}\n\n"
        system_prompt += f"With this context, please chat with the user, always staying in character as {self.name}."
        return system_prompt
    
    def chat(self, message, history):
        messages = [{"role": "system", "content": self.system_prompt()}] + history + [{"role": "user", "content": message}]
        done = False
        while not done:
            response = self.openai.chat.completions.create(model="gpt-4o-mini", messages=messages, tools=tools)
            if response.choices[0].finish_reason=="tool_calls":
                message = response.choices[0].message
                tool_calls = message.tool_calls
                results = self.handle_tool_call(tool_calls)
                messages.append(message)
                messages.extend(results)
            else:
                done = True
        return response.choices[0].message.content
    

# --- ADD THIS VERIFICATION FUNCTION ABOVE THE MAIN BLOCK ---
def verify_turnstile(token):
    if not token or len(token) < 10:
        return gr.update(), gr.update()

    # LOGGING: This is the most important line for debugging
    print(f"DEBUG: Server received token: {token[:15]}...") 

    secret_key = os.getenv("TURNSTILE_SECRET_KEY")
    response = requests.post(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify",
        data={"secret": secret_key, "response": token}
    )
    result = response.json()
    print(f"DEBUG: Cloudflare result: {result}")

    if result.get("success"):
        # Hide captcha (verify_col), Show chat (chat_col)
        print("SUCCESS: Turning off captcha and turning on chat.")
        return gr.update(visible=False), gr.update(visible=True)
    else:
        # Error state
        print("FAILURE: Validation failed.")
        return gr.update(visible=True), gr.update(visible=False)

if __name__ == "__main__":
    me = Me()
    site_key = os.getenv("TURNSTILE_SITE_KEY")

    head_html = """
    <script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script>
    <script>
    function onTurnstileSuccess(token) {
        // Find the textbox specifically by its data-testid or ID
        const el = document.querySelector('#token-input textarea');
        if (el) {
            el.value = token;
            el.dispatchEvent(new Event('input', { bubbles: true }));
            console.log("Token sent to Python.");
        }
    }
    </script>
    """

    # CSS to hide the bridge element
    custom_css = "#token-input { display: none !important; }"

    with gr.Blocks(head=head_html, theme=gr.themes.Glass(), css=custom_css) as demo:
        # 1. The Bridge (Outside the columns for stability)
        token_input = gr.Textbox(visible=True, elem_id="token-input")

        # 2. The Verification Screen
        with gr.Column(visible=True) as verify_col:
            gr.Markdown("### 🛡️ Human Verification\nPlease complete the challenge to proceed.")
            gr.HTML(f'<div class="cf-turnstile" data-sitekey="{site_key}" data-callback="onTurnstileSuccess"></div>')

        # 3. The Chat Screen
        with gr.Column(visible=False) as chat_col:
            gr.ChatInterface(
                me.chat,
                type="messages",
                title="💼 Prashant Bhardwaj's Career AI",
                description="I'm here to answer questions about my journey, background and skills.",
                textbox=gr.Textbox(placeholder="Type a message...", container=True),
                examples=["Tell me about your latest projects.", "What are your core skills?"],
                theme=gr.themes.Glass() # This ensures the aesthetic matches
            )

        def check_token(token):
            if not token: return gr.update(), gr.update()
            
            # Simple validation call
            secret = os.getenv("TURNSTILE_SECRET_KEY")
            r = requests.post("https://challenges.cloudflare.com/turnstile/v0/siteverify", 
                              data={"secret": secret, "response": token})
            
            if r.json().get("success"):
                return gr.Column(visible=False), gr.Column(visible=True)
            return gr.update(), gr.update()

        token_input.change(check_token, inputs=[token_input], outputs=[verify_col, chat_col])

    # Let Hugging Face handle the launch defaults
    demo.launch()