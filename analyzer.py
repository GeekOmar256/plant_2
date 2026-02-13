import base64
import json
import os
from openai import OpenAI


SYSTEM_PROMPT = """You are an expert plant pathologist. Analyze the provided plant image and respond ONLY with a valid JSON object (no markdown, no extra text) using this exact structure:

{
  "plant": "identified plant name or 'Unknown'",
  "disease": "identified disease name or 'Healthy' if no disease detected",
  "severity": "None | Low | Medium | High | Critical",
  "recommendations": [
    "First recommendation",
    "Second recommendation"
  ],
  "summary": "A brief one-sentence diagnosis summary"
}

Guidelines:
- If the plant appears healthy, set disease to "Healthy" and severity to "None"
- Provide 2-4 practical, actionable recommendations
- If you cannot identify the plant, still assess visible health issues
- The summary should be concise and informative"""


def analyze_plant(image_bytes):
    """
    Send a plant image to GPT-4o for disease analysis.

    Args:
        image_bytes: JPEG image as bytes

    Returns:
        dict with keys: plant, disease, severity, recommendations, summary
        Returns an error dict if analysis fails.
    """
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    b64_image = base64.b64encode(image_bytes).decode("utf-8")

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Analyze this plant image for diseases and health issues.",
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{b64_image}",
                                "detail": "high",
                            },
                        },
                    ],
                },
            ],
            max_tokens=1000,
        )

        content = response.choices[0].message.content.strip()

        # Strip markdown code fences if present
        if content.startswith("```"):
            content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

        result = json.loads(content)
        return result

    except json.JSONDecodeError:
        return {
            "plant": "Unknown",
            "disease": "Analysis Error",
            "severity": "Unknown",
            "recommendations": ["Please try capturing another image."],
            "summary": "Could not parse the analysis response.",
        }
    except Exception as e:
        return {
            "plant": "Unknown",
            "disease": "Analysis Error",
            "severity": "Unknown",
            "recommendations": ["Check your OpenAI API key and internet connection."],
            "summary": f"Analysis failed: {e}",
        }
