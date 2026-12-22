# Laddu — Personal AI Desktop Assistant

## Project Foundation

Act as a senior Python software engineer, AI engineer, and software architect.

We are building a personal AI desktop assistant named **Laddu**, inspired by Siri, Google Assistant, and JARVIS.

Laddu will eventually support voice conversations, wake-word detection, desktop automation, persistent memory, local AI, browser automation, and intelligent task execution.

## 1. Project Information

- **Project Name:** Laddu
- **Assistant Name:** Laddu
- **Username:** Saurabh
- **Wake Word:** Hey Laddu
- **Version:** 0.1.0
- **Architecture:** Modular, local-first, cross-platform
- **Development Approach:** Incremental and feature-driven

## 2. System Constraints

- RAM: 8 GB
- Primary operating system: Linux
- Future operating systems: Windows and macOS
- Assume CPU-only inference
- Optimize for low memory consumption
- Minimize background CPU usage
- Prioritize responsiveness and modularity
- Avoid unnecessary background services
- Support low-resource hardware

## 3. Technology Stack

| Component                | Technology            |
| ------------------------ | --------------------- |
| Programming Language     | Python 3.12           |
| Package Manager          | uv                    |
| Desktop GUI              | PySide6               |
| Speech Recognition       | Whisper.cpp           |
| Text-to-Speech           | Sherpa-ONNX           |
| Wake Word Detection      | Sherpa-ONNX KWS       |
| Voice Activity Detection | Silero VAD            |
| Cloud AI                 | OpenAI API            |
| Local AI                 | Ollama                |
| Local LLM                | Qwen2.5 1.5B Instruct |
| Quantization             | Q4_K_M                |
| Database                 | SQLite                |
| Data Validation          | Pydantic              |
| System Monitoring        | psutil                |
| Browser Automation       | Playwright            |
| Testing                  | pytest                |
| Formatting and Linting   | Ruff                  |
| Application Packaging    | PyInstaller           |

Only install dependencies required for the current implementation.

## 4. Architectural Principles

1. Follow modular architecture.
2. Follow SOLID principles.
3. Follow DRY and KISS principles.
4. Use Python type hints.
5. Maintain separation of concerns.
6. Keep operating-system-specific code isolated.
7. Use dependency injection where appropriate.
8. Implement proper logging and exception handling.
9. Use lazy loading for resource-intensive components.
10. Keep AI providers interchangeable.
11. Design for offline functionality.
12. Never execute unrestricted AI-generated shell commands.
13. Avoid unnecessary dependencies and premature complexity.
14. Design reusable and independently testable modules.
15. Maintain cross-platform compatibility.
16. Prioritize security and user privacy.

## 5. Current Objective

Build the initial project foundation and a functional, lightweight, text-based personal assistant.

Do not implement the following features yet.

- Voice recognition
- Text-to-speech
- LLM integration
- Graphical user interface
- Wake-word detection
- Browser automation
- Advanced desktop automation
- Vector databases
- Background services

## 6. Project Structure

```text
laddu/
├── src/
│   └── laddu/
│       ├── __init__.py
│       ├── __main__.py
│       ├── main.py
│       ├── core/
│       │   ├── __init__.py
│       │   ├── assistant.py
│       │   ├── command_router.py
│       │   └── config.py
│       ├── skills/
│       │   ├── __init__.py
│       │   ├── greetings.py
│       │   ├── datetime_skill.py
│       │   └── system_info.py
│       ├── platforms/
│       │   ├── __init__.py
│       │   └── base.py
│       └── utils/
│           ├── __init__.py
│           └── logger.py
├── tests/
│   ├── test_assistant.py
│   ├── test_command_router.py
│   └── test_system_info.py
├── docs/
│   ├── architecture.md
│   └── roadmap.md
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
└── README.md
```

## 7. Initial Features

- [ ] Interactive command-line interface
- [ ] Personalized greetings
- [ ] Current time
- [ ] Current date
- [ ] CPU usage
- [ ] RAM usage
- [ ] Disk usage
- [ ] Operating system information
- [ ] Battery information where available
- [ ] Help command
- [ ] Graceful exit
- [ ] Unknown command handling
- [ ] Case-insensitive command matching
- [ ] Configurable username
- [ ] Configurable assistant name
- [ ] Basic logging
- [ ] Exception handling
- [ ] Unit testing

## 8. Default Configuration

```env
ASSISTANT_NAME=Laddu
USER_NAME=Saurabh
WAKE_WORD=Hey Laddu
LOG_LEVEL=INFO
DEBUG=false
```

## 9. Expected Interaction

```text
Laddu: Hello, Saurabh! How can I help you today?

You: hello
Laddu: Hello, Saurabh!

You: what is your name
Laddu: My name is Laddu. I am your personal AI assistant.

You: what time is it
Laddu: It is 4:30 PM.

You: what is today's date
Laddu: Today is Tuesday, December 22, 2026.

You: ram usage
Laddu: Your system is using 3.2 GB out of 8 GB RAM.

You: cpu usage
Laddu: Your current CPU usage is 12%.

You: system info
Laddu: You are running Linux with 8 GB RAM.

You: help
Laddu: Here are the commands I currently support.

You: exit
Laddu: Goodbye, Saurabh!
```

All system information, dates, and times must be retrieved dynamically. The values above are illustrative examples.

## 10. Performance Requirements

Optimize the application for a system with 8 GB RAM.

| Metric                  | Target                    |
| ----------------------- | ------------------------- |
| Idle Application RAM    | Below 100 MB              |
| Idle CPU Usage          | Below 1%                  |
| Startup Time            | Below 2 seconds           |
| Simple Command Response | Below 500 ms              |
| Internet Dependency     | None for initial features |
| GPU Requirement         | None                      |

- Avoid busy-wait loops.
- Avoid unnecessary threads.
- Avoid unnecessary background processes.
- Do not download or load AI models yet.
- Avoid installing unnecessary dependencies.
- Measure actual performance where possible.
- Report any performance targets that cannot be verified.

## 11. Security Requirements

- Never hardcode API keys or credentials.
- Keep environment files out of version control.
- Validate user input.
- Avoid arbitrary shell command execution.
- Never use `eval()` or `exec()` on user input.
- Avoid logging sensitive information.
- Require explicit confirmation for destructive actions.
- Follow the principle of least privilege.

## 12. Development Instructions

1. Inspect the existing workspace before making changes.
2. Explain the proposed architecture briefly.
3. Initialize the project using uv.
4. Configure Python 3.12.
5. Create all required directories and files.
6. Install only necessary dependencies.
7. Implement complete, working Python code.
8. Add meaningful type hints and docstrings.
9. Implement centralized configuration.
10. Implement modular command routing.
11. Add unit tests for all supported commands.
12. Configure Ruff for linting and formatting.
13. Run the application and tests.
14. Fix any errors encountered.
15. Measure application resource usage.
16. Write developer-friendly documentation.
17. Explain how each module works.
18. Provide commands required to run the project.

Create the actual project files in the workspace.

Do not use pseudocode or incomplete implementations.

## 13. Acceptance Criteria

The following commands should work successfully.

```bash
uv sync
uv run python -m laddu
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

- All implemented features must work correctly.
- All tests must pass.
- The application must handle invalid commands gracefully.
- The application must handle keyboard interruptions gracefully.
- The application must work without an internet connection after installation.

## 14. Future Development Roadmap

| Milestone | Objective                               |
| --------- | --------------------------------------- |
| 1         | Python Core and CLI                     |
| 2         | Speech Recognition and TTS              |
| 3         | Wake Word Detection                     |
| 4         | LLM Integration                         |
| 5         | Linux Desktop Automation                |
| 6         | Desktop GUI                             |
| 7         | Memory and Personalization              |
| 8         | Browser Automation                      |
| 9         | Offline AI and Performance Optimization |
| 10        | Windows Support                         |
| 11        | macOS Support                           |
| 12        | Testing, Packaging and Release          |

Development should be driven by feature completion and stability, without fixed timelines.

Use this roadmap as architectural context only.

## 15. Code Quality Standards

- Write clean, readable, maintainable code.
- Follow PEP 8 conventions.
- Use descriptive variable and function names.
- Keep functions focused on a single responsibility.
- Avoid unnecessary abstractions.
- Document important architectural decisions.
- Maintain backward compatibility where practical.
- Write tests alongside new functionality.
- Avoid premature optimization.
- Keep hardware limitations in mind.

## 16. Expected Final Report

After completing implementation, provide the following.

1. Project summary
2. Final folder structure
3. Implemented features
4. Dependencies installed
5. Architecture explanation
6. Instructions to run the application
7. Test results
8. Performance report
9. Known limitations
10. Suggested improvements
11. Recommended next development milestone

---

**Complete only the initial project foundation and CLI implementation.**

**Prioritize simplicity, maintainability, performance, privacy, and scalability.**

**Begin implementation.**
