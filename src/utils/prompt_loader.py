from pathlib import Path
import yaml


def load_prompt(prompt_filename: str) -> str:
    """
    Load a prompt from the prompts/ directory relative to src/
    """
    # Get the directory of the current file (src/utils)
    current_file_dir = Path(__file__).resolve().parent

    # Go one level up to src/
    src_dir = current_file_dir.parent

    # Build path to prompts/
    prompt_path = src_dir / "prompts" / prompt_filename

    if not prompt_path.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {prompt_path}\n"
            f"Expected location: src/prompts/{prompt_filename}"
        )

    with prompt_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
        if "prompt" not in data:
            raise KeyError("YAML file must contain a top-level key 'prompt'")
        return data["prompt"].strip()