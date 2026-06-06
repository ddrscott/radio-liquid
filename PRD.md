## Product Requirement Document (PRD)## Project Name: Project Autonomous Radio Engine (PARE)
Author: AI Collaborator
Date: June 5, 2026
Status: Draft
------------------------------
## 1. Executive Summary & Objective
The objective of this project is to build an autonomous, 24/7 digital radio broadcast station running entirely on a single local NVIDIA RTX 3090 (24GB VRAM). The system will utilize an agentic text pipeline to generate dynamic radio scripts, convert those scripts into lifelike audio banter, seamlessly mix the banter with music tracks, and stream the final production continuously to standard streaming platforms without human intervention.
------------------------------
## 2. System Architecture Overview
The system relies on a modular, decoupled pipeline architecture to prevent bottlenecks and ensure zero "dead air" on the stream.

+-----------------------------------------------------------------------------------+

|                              LOCAL HOST (RTX 3090)                                |
|                                                                                   |
|  +------------------------+      +-------------------+      +------------------+  |
|  |     vLLM Engine        | ---> |  Pydantic AI Team | ---> |   TTS Engine     |  |
|  | (Quantized LLM Host)   | <--- | (Script Factory)  |      | (Audio Engine)   |  |
|  +------------------------+      +-------------------+      +------------------+  |
|                                                                      |            |
+----------------------------------------------------------------------|------------+
                                                                       v
                                                              +------------------+

                                                              | Liquidsoap Queue |
                                                              +------------------+

                                                                       |
                                                                       v
                                                              +------------------+
                                                              |  Streaming Pod   |
                                                              | (YouTube Live /  |
                                                              | Icecast Server)  |
                                                              +------------------+

------------------------------
## 3. Functional Requirements## 3.1 LLM Inference Engine (Text Generation Base)

* Core Tool: vLLM
* Requirement: Must serve as an OpenAI-compatible API layer (http://localhost:8000/v1).
* Concurrency: Must utilize continuous batching to handle multi-turn, multi-agent calls without hanging.
* VRAM Cap: Engine must be strictly locked to a designated percentage of VRAM to prevent Out-Of-Memory (OOM) errors during simultaneous speech generation.

## 3.2 Script Factory Layer (Agentic Layer)

* Core Tool: Pydantic AI Framework
* Requirement: Agents must inject external data (e.g., local time, music track metadata, web-scraped news trivia) using native dependency injection.
* Strict Schema Outputs: All outputs sent to the audio engine must match a strict Pydantic BaseModel schema. Conversation filler or unvalidated text from the LLM must be rejected.
* Output Format Schema:

class RadioSegment(BaseModel):
    segment_id: str
    segment_type: Literal['intro', 'music_segue', 'news_break', 'ad_read']
    music_bed_metadata: str  # Music playing under the voice
    spoken_script: str       # Clean text stripped of stage directions


## 3.3 Audio Generation Layer (Text-to-Speech)

* Core Tool: Local state-of-the-art TTS engine (e.g., ChatTTS or Bark).
* Requirement: Must support conversational speech markers (e.g., breathing, realistic laughter, pause formatting).
* Execution: Must monitor directory watchers or database queues to pick up raw text strings from RadioSegment.spoken_script and write .wav or .mp3 exports to a shared buffer.

## 3.4 Broadcast & Streaming Automation Layer

* Core Tool: Liquidsoap + Icecast/Direct RTMP stream.
* Requirement: Must manage a dynamic playlist.
* Audio Mixing: Must overlay the host speech audio files dynamically on top of background tracks (ducking the music volume down during speech, raising it back up when finished).
* Fail-Safe: Must maintain a backup looping music queue to ensure zero dead air if an agentic script or audio generation pipeline falls behind schedule.

------------------------------
## 4. Technical Specifications & Hardware Budgeting (RTX 3090)
The entire pipeline must share the 24GB VRAM budget of your RTX 3090. Memory allocation is partitioned strictly as follows:

| Component | Software Selection | VRAM Footprint | Strategy |
|---|---|---|---|
| LLM Inference | vLLM Engine | ~8.0 GB | Run an 8B Parameter Model (e.g., Llama 3.1) in AWQ/GPTQ 4-bit quantization. Limit gpu_memory_utilization to 0.35–0.40. |
| Agentic Client | Pydantic AI | ~0.0 GB | CPU-bound Python processes; negligible VRAM footprint. |
| Audio Engine | Local TTS Engine | ~6.0 – 8.0 GB | Dedicate remaining VRAM to parallel TTS compilation. |
| System Overhead | Linux Kernel / CUDA | ~1.5 GB | Minimal background GUI footprint. |
| VRAM Buffer Room | Safety Margin | ~6.5 GB | Dynamic allocation for token context expansion or high-density TTS audio chunks. |

------------------------------
## 5. Sample Core Implementation Workflow## Step 1: Launching the vLLM Server (Terminal)
The server must be restricted to leave a footprint open for the audio layers:

vllm serve neuralmagic/Meta-Llama-3.1-8B-Instruct-quantized.w4a16 \
  --port 8000 \
  --gpu-memory-utilization 0.40 \
  --max-model-len 4096

## Step 2: The Agent To Buffer Production Script (Python)

import asynciofrom pydantic_ai import Agentfrom pydantic_ai.models.openai import OpenAIChatModelfrom .models import RadioSegment  # Matches Schema in Sec 3.2
# Point to local restricted vLLM instancevllm_backend = OpenAIChatModel(
    model_name='neuralmagic/Meta-Llama-3.1-8B-Instruct-quantized.w4a16',
    base_url='http://localhost:8000/v1',
    api_key='local-radio'
)
dj_agent = Agent(
    model=vllm_backend,
    result_type=RadioSegment,
    system_prompt="You are a late night radio DJ. Output structured segments only."
)
async def pipeline_loop():
    while True:
        # 1. Fetch upcoming song info from playlist database
        upcoming_song = "Comfortably Numb by Pink Floyd"
        
        # 2. Run Agent
        result = await dj_agent.run(f"Generate banter transitioning into {upcoming_song}")
        segment_data: RadioSegment = result.data
        
        # 3. Hand over clean script to TTS Engine
        await generate_tts_audio(segment_data.spoken_script, output_path="/radio/buffer/next_host.wav")
        
        # 4. Wait for Liquidsoap queue signal before creating the next block
        await asyncio.sleep(180) 

------------------------------
## 6. Non-Functional Requirements & Security

* Resilience: The Pydantic AI agent loop must catch all validation errors. If an LLM response breaks validation, it must immediately fallback to a pre-defined static script layout rather than crashing the loop.
* Latency Target: The TTS engine must process a 30-second script fragment in under 10 seconds to maintain a comfortable file buffer queue.
* Security: Keep the vLLM server bound strictly to localhost to ensure external actors cannot hijack the API endpoints and manipulate broadcast content.
