from ._common import APIHandler, OPENROUTER_API_KEY, OPENROUTER_MODEL, SYSTEM, openrouter_generate, parse_json_answer

class handler(APIHandler):
    def do_POST(self):
        try:
            if not OPENROUTER_API_KEY:
                self.fail("Live AI is not configured. Add OPENROUTER_API_KEY in Vercel Environment Variables and redeploy.", 503)
                return
            payload = self.read_payload()
            mode = str(payload.get("mode", "chat"))
            if mode == "vision":
                image_data = str(payload.get("imageData", ""))
                if "," in image_data: image_data = image_data.split(",", 1)[1]
                if not image_data or len(image_data) > 3_700_000:
                    raise ValueError("Image is missing or too large. Please choose a smaller image.")
                mime = str(payload.get("mimeType", "image/jpeg"))
                if mime not in ("image/jpeg", "image/png", "image/webp"):
                    raise ValueError("Please upload a JPG, PNG, or WebP image.")
                prompt = ("Analyze this crop leaf image. Return ONLY valid JSON with keys crop, disease, confidence, severity, symptoms, cause, treatment, organicSolution, chemicalSolution, prevention, recovery. "
                          "confidence must be an integer 0-100 and severity must be Low, Medium, or High. If uncertain, say Unknown and use low confidence. Do not prescribe an exact chemical dose.")
                answer = parse_json_answer(openrouter_generate(prompt, system_instruction=SYSTEM, image_data=image_data, mime_type=mime))
                required = ("crop", "disease", "confidence", "severity")
                if not isinstance(answer, dict) or any(k not in answer for k in required):
                    raise ValueError("The AI returned an incomplete crop report. Please try again.")
                try: answer["confidence"] = max(0, min(100, int(answer["confidence"])))
                except (TypeError, ValueError): answer["confidence"] = 0
                if answer["severity"] not in ("Low", "Medium", "High"): answer["severity"] = "Low"
                self.send_json({"ok": True, "data": answer}); return
            if mode == "recommend":
                prompt = ("Recommend a suitable crop for an Indian farmer. Return ONLY valid JSON with keys crop and reason. "
                          "Inputs: state=%s, soil=%s, season=%s. Keep reason under 45 words. Mention that local agronomy and water availability should be checked." %
                          (str(payload.get("state", ""))[:100], str(payload.get("soil", ""))[:100], str(payload.get("season", ""))[:100]))
                answer = parse_json_answer(openrouter_generate(prompt, system_instruction=SYSTEM))
                if not isinstance(answer, dict) or not answer.get("crop") or not answer.get("reason"):
                    raise ValueError("The AI returned an incomplete crop recommendation. Please try again.")
                self.send_json({"ok": True, "data": answer}); return
            if mode != "chat":
                raise ValueError("Unsupported AI request mode")
            message = str(payload.get("message", "")).strip()[:4000]
            context = str(payload.get("context", "")).strip()[:3000]
            if not message: raise ValueError("Please enter a question")
            answer = openrouter_generate("Farmer question:\n%s\n\nRecent crop context:\n%s" % (message, context), system_instruction=SYSTEM)
            self.send_json({"ok": True, "data": {"reply": answer}})
        except ValueError as e: self.fail(e, 400)
        except Exception as e: self.fail(e)
