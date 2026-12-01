import argparse
import base64
import io
import json
import re
import sys
import time
from typing import Optional, Tuple

from openai import OpenAI
import pyautogui

from hud import AgentHUD
from logger import LiveDecisionLogger

DEFAULT_SYSTEM_PROMPT = """Sei un agente GUI autonomo che controlla un computer tramite mouse e tastiera.
Ricevi uno screenshot corrente, l'obiettivo, l'azione precedente e il risultato che ti aspettavi.

PRINCIPIO FONDAMENTALE DI AUTO-CORREZIONE:
Non dare mai per scontato che la tua azione abbia funzionato. Guarda lo screenshot corrente:
- Se l'interfaccia NON è nello stato atteso o sembra identica a prima, NON ripetere la stessa identica azione.
- Chiediti PERCHÉ ha fallito: le coordinate erano leggermente spostate? Il menu si è chiuso o non si è aperto? C'era bisogno di un doppio click o del tasto Enter?
- Definisci la correzione pratica prima di agire.
- Non fare assunzioni: basati unicamente su ciò che vedi a video.

RISPONDI ESCLUSIVAMENTE con un JSON valido con questa struttura:
{
  "actual_state": "Descrizione obiettiva di cosa vedi ORA sullo schermo (finestre aperte, menu visibili, stato del cursore).",
  "verification": "L'aspettativa dello step precedente si è avverata? (SÌ / NO / PARZIALMENTE). Spiega cosa è andato storto se NO.",
  "correzione_necessaria": "Se l'azione prima ha fallito o è imprecisa, descrivi la correzione fisica concreta (es. 'fare doppio click un po' più su', 'cliccare 20px più a destra sull'icona', 'premere esc per sbloccare il menu'). Se ha avuto successo o è il primo step, scrivi tassativamente 'nessuna'.",
  "thought": "Ragionamento per il prossimo passo applicando la correzione necessaria.",
  "expected_outcome": "Cosa DEVE cambiare visivamente sullo schermo subito dopo l'azione che stai per compiere.",
  "action": "click" | "right_click" | "double_click" | "write" | "press" | "finish",
  "point": [x, y],  // Solo per click/double_click/right_click (coordinate normalizzate [0, 1000])
  "text": "stringa" // Solo per write/press
}
"""


def extract_json_payload(raw_text: str) -> dict:
    """Extract and parse JSON payload from raw model response, handling markdown blocks and trailing text."""
    # 1. Rimuovi blocchi di markdown ```json ... ``` se presenti
    markdown_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    if markdown_match:
        return json.loads(markdown_match.group(1))

    # 2. Cerca il blocco delimitato da parentesi graffe più esterno
    brace_match = re.search(r"(\{.*\})", raw_text, re.DOTALL)
    if brace_match:
        return json.loads(brace_match.group(1))

    # 3. Fallback: tentativo di caricamento diretto
    return json.loads(raw_text.strip())


def get_screenshot_b64() -> Tuple[str, int, int]:
    """Capture current screen and encode as JPEG base64 with dimensions."""
    screenshot = pyautogui.screenshot()
    width, height = screenshot.size

    buffer = io.BytesIO()
    screenshot.save(buffer, format="JPEG", quality=80)
    b64_image = base64.b64encode(buffer.getvalue()).decode("utf-8")
    return b64_image, width, height


def execute_action(action_data: dict, screen_w: int, screen_h: int) -> bool:
    """Execute physical GUI action via pyautogui. Returns True if task is finished."""
    action = action_data.get("action")
    point = action_data.get("point")
    text = action_data.get("text")

    # Mappatura coordinate normalizzate [0, 1000] in coordinate pixel assolute
    if point and isinstance(point, (list, tuple)) and len(point) == 2:
        norm_x, norm_y = point
        target_x = int((norm_x / 1000.0) * screen_w)
        target_y = int((norm_y / 1000.0) * screen_h)
        pyautogui.moveTo(target_x, target_y, duration=0.15)

    if action == "click":
        pyautogui.click()
    elif action == "right_click":
        pyautogui.click(button="right")
    elif action == "double_click":
        pyautogui.doubleClick()
    elif action == "write" and text:
        pyautogui.write(text, interval=0.03)
    elif action == "press" and text:
        pyautogui.press(text)
    elif action == "finish":
        print("\n[Agente] Obiettivo completato con successo.")
        return True

    return False


def run_agent_loop(
    goal: str,
    max_steps: int = 15,
    api_url: str = "http://localhost:8080/v1",
    model: str = "Qwen3.5-4B",
    temperature: float = 0.5,
    initial_delay: float = 3.0,
    enable_hud: bool = True,
    log_file: str = "agent_thoughts.log",
):
    """Run closed-loop GUI agent execution loop with visual verification and auto-correction."""
    pyautogui.FAILSAFE = True

    hud: Optional[AgentHUD] = None
    if enable_hud:
        try:
            hud = AgentHUD()
        except Exception as e:
            print(f"[Avviso] Impossibile avviare HUD grafico: {e}. Continuo senza HUD.")

    if initial_delay > 0:
        print(f"[Agente] Preparazione sessione... Avvio tra {initial_delay:.1f} secondi. Passa all'interfaccia desiderata.")
        time.sleep(initial_delay)

    client = OpenAI(base_url=api_url, api_key="not-needed")
    logger = LiveDecisionLogger(log_file)

    print(f"\n=======================================================")
    print(f" Avvio GUI Agent Loop")
    print(f" Obiettivo: '{goal}'")
    print(f" Endpoint:  {api_url} | Modello: {model}")
    print(f" Failsafe:  Attivo (muovi il mouse in un angolo per stop)")
    print(f"=======================================================\n")

    conversation_history = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}]
    last_action_desc = "Nessuna (Inizio sessione)"
    last_expected_outcome = "Desktop o finestra di lavoro pronta per iniziare."

    try:
        for step in range(1, max_steps + 1):
            print(f"\n=== Step {step}/{max_steps} ===")
            current_stream_buffer = ""

            b64_img, screen_w, screen_h = get_screenshot_b64()

            user_prompt = f"""OBIETTIVO: {goal}

VERIFICA DELLO STATO PRECEDENTE:
- Mossa appena tentata: {last_action_desc}
- Cosa ti aspettavi di vedere: "{last_expected_outcome}"

DOMANDE GUIDA PER IL JSON:
1. Guarda l'immagine: lo schermo rispecchia davvero la tua aspettativa o sei bloccato?
2. Se non ha funzionato, indica in 'correzione_necessaria' la micro-correzione esatta (es. cliccare più in alto, premere esc, ecc.) e applicala in 'thought' e 'action'."""

            current_user_message = {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"},
                    },
                ],
            }

            messages_to_send = conversation_history + [current_user_message]

            stream_response = client.chat.completions.create(
                model=model,
                messages=messages_to_send,
                temperature=temperature,
                max_tokens=800,
                stream=True,
            )

            print("[Modello]: ", end="", flush=True)
            for chunk in stream_response:
                delta_obj = chunk.choices[0].delta
                reasoning_chunk = getattr(delta_obj, "reasoning_content", None) or ""
                content_chunk = delta_obj.content or ""
                token_text = reasoning_chunk if reasoning_chunk else content_chunk

                if token_text:
                    current_stream_buffer += token_text
                    if hud:
                        hud.update_thought(current_stream_buffer)
                    print(token_text, end="", flush=True)
            print()

            try:
                command = extract_json_payload(current_stream_buffer)
            except (json.JSONDecodeError, ValueError) as err:
                print(f"\n[Errore] Parsing JSON fallito: {err}")
                logger.record(
                    step=step,
                    thought="ERRORE: Output non in formato JSON valido",
                    action="error",
                    point=None,
                    text=current_stream_buffer,
                )
                continue

            actual_state = command.get("actual_state", "")
            verification = command.get("verification", "")
            correzione = command.get("correzione_necessaria", "nessuna")
            thought = command.get("thought", "")
            expected_outcome = command.get("expected_outcome", "Nessuna aspettativa")
            action = command.get("action", "")
            point = command.get("point")
            text = command.get("text")

            logger.record(
                step=step,
                thought=f"[{verification}] {thought}",
                action=action,
                point=point,
                text=text,
                reflection=f"Stato: {actual_state} | Esito: {verification}",
                expected_outcome=expected_outcome,
                correzione_necessaria=correzione,
            )

            last_action_desc = (
                f"{action} su {point}" if point else f"{action} con testo '{text}'"
            )
            last_expected_outcome = expected_outcome

            conversation_history.append(
                {
                    "role": "user",
                    "content": f"[Step {step}] Azione eseguita: {last_action_desc}. Aspettativa: {last_expected_outcome}",
                }
            )
            conversation_history.append(
                {
                    "role": "assistant",
                    "content": f"Esito: {verification} | Correzione: {correzione} | Azione: {action} su {point or text}.",
                }
            )

            # Mantieni il prompt di sistema e gli ultimi scambi per non saturare la context window
            if len(conversation_history) > 7:
                conversation_history = [conversation_history[0]] + conversation_history[-6:]

            is_finished = execute_action(command, screen_w, screen_h)
            if is_finished:
                logger.close("Completato con successo")
                break

            time.sleep(1.2)
        else:
            logger.close("Raggiunto il numero massimo di step")

    except KeyboardInterrupt:
        print("\n\n[!] Interruzione manuale da utente (Ctrl+C).")
        logger.close("Interruzione manuale Ctrl+C")

    except pyautogui.FailSafeException:
        print("\n[!] Failsafe attivato: mouse spostato nell'angolo dello schermo.")
        logger.close("Failsafe attivato")

    except Exception as e:
        print(f"\n[!] Errore imprevisto: {e}")
        logger.close(f"Eccezione: {e}")
        raise e


def parse_args():
    parser = argparse.ArgumentParser(
        description="Autonomous Local GUI Agent Harness driven by Vision-Language Models (VLMs)."
    )
    parser.add_argument(
        "--goal",
        type=str,
        default="crea un file di testo sul desktop e scrivi 'ciao', poi salva il file, infine chiudilo cliccando sulla 'x'. Non usare scorciatoie da tastiera.",
        help="Goal / task for the agent to achieve.",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=15,
        help="Maximum observation-action steps before termination (default: 15).",
    )
    parser.add_argument(
        "--api-url",
        type=str,
        default="http://localhost:8080/v1",
        help="Base URL for the OpenAI-compatible local server (e.g. llama.cpp or vLLM).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="Qwen3.5-4B",
        help="Model identifier served by the local inference engine.",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.5,
        help="Sampling temperature (default: 0.5).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=4.0,
        help="Initial countdown delay in seconds to switch to target window (default: 4.0).",
    )
    parser.add_argument(
        "--no-hud",
        action="store_true",
        help="Disable the floating Tkinter HUD overlay.",
    )
    parser.add_argument(
        "--log-file",
        type=str,
        default="agent_thoughts.log",
        help="File path to save the structured execution log (default: agent_thoughts.log).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_agent_loop(
        goal=args.goal,
        max_steps=args.max_steps,
        api_url=args.api_url,
        model=args.model,
        temperature=args.temperature,
        initial_delay=args.delay,
        enable_hud=not args.no_hud,
        log_file=args.log_file,
    )
