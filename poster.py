import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk
import pytesseract
import cv2
import json
import os
import re

class UniversalMagazineEditor:

    def __init__(self, root):
        self.root = root
        self.root.title("Magazine OCR: Paragraph Hint System")
        self.root.geometry("1300x900")
        self.root.configure(bg="#0f0f0f")

        self.entries = {}
        self.detected_data = []
        self.original_img = None
        self.tk_img = None

        self.setup_tesseract()
        self.build_layout()

    def setup_tesseract(self):
        paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Tesseract-OCR\tesseract.exe",
            r"/usr/bin/tesseract"
        ]
        for p in paths:
            if os.path.exists(p):
                pytesseract.pytesseract.tesseract_cmd = p
                break

    def build_layout(self):
        main = tk.PanedWindow(self.root, orient="horizontal", bg="#1a1a1a", sashwidth=6)
        main.pack(fill="both", expand=True)

        # LEFT PANEL: Preview
        left = tk.Frame(main, bg="black")
        main.add(left, width=800)

        top_bar = tk.Frame(left, bg="#111", pady=10)
        top_bar.pack(fill="x")

        tk.Button(top_bar, text="SCAN PAGE", command=self.load_and_scan,
                  bg="#e2b127", fg="black", font=("Arial", 10, "bold"), padx=15).pack(side="left", padx=10)

        self.export_btn = tk.Button(top_bar, text="EXPORT JSON", command=self.export_json,
                                   state="disabled", bg="#333", fg="#888", font=("Arial", 10, "bold"), padx=15)
        self.export_btn.pack(side="left", padx=10)

        self.status = tk.Label(top_bar, text="Ready", bg="#111", fg="#00ff00", font=("Arial", 10))
        self.status.pack(side="left", padx=20)

        self.preview = tk.Canvas(left, bg="#0a0a0a", highlightthickness=0)
        self.preview.pack(fill="both", expand=True, padx=5, pady=5)

        # RIGHT PANEL: Form
        right = tk.Frame(main, bg="#111")
        main.add(right, width=500)

        container = tk.Frame(right, bg="#111")
        container.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(container, bg="#111", highlightthickness=0)
        scroll = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        self.form = tk.Frame(self.canvas, bg="#111")

        self.form.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.form, anchor="nw", width=460)
        self.canvas.configure(yscrollcommand=scroll.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def update_preview(self, img):
        self.root.update_idletasks()
        cw, ch = self.preview.winfo_width(), self.preview.winfo_height()
        if cw < 10: cw, ch = 780, 850
        iw, ih = img.size
        ratio = min(cw/iw, ch/ih)
        resized = img.resize((int(iw*ratio), int(ih*ratio)), Image.Resampling.LANCZOS)
        self.tk_img = ImageTk.PhotoImage(resized)
        self.preview.delete("all")
        self.preview.create_image(cw//2, ch//2, image=self.tk_img, anchor="center")

    def load_and_scan(self):
        path = filedialog.askopenfilename(filetypes=[("Images", "*.png;*.jpg;*.jpeg;*.webp")])
        if not path: return

        self.status.config(text="Analyzing Layout...", fg="yellow")
        self.root.update()

        self.original_img = Image.open(path).convert("RGB")
        self.update_preview(self.original_img)
        self.detected_data = []

        try:
            img = cv2.imread(path)
            h, w = img.shape[:2]
            img_scaled = cv2.resize(img, (w*2, h*2), interpolation=cv2.INTER_CUBIC)
            gray = cv2.cvtColor(img_scaled, cv2.COLOR_BGR2GRAY)
            denoised = cv2.fastNlMeansDenoising(gray, h=10)
            thresh = cv2.adaptiveThreshold(denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
                                          cv2.THRESH_BINARY, 11, 2)

            data = pytesseract.image_to_data(thresh, output_type=pytesseract.Output.DICT, config="--oem 3 --psm 3")

            paragraphs = {}
            text_boxes = []

            for i in range(len(data["text"])):
                txt = data["text"][i].strip()
                conf = int(float(data["conf"][i]))

                if conf < 60 or len(txt) < 1: continue
                if not re.search("[A-Za-z0-9]", txt): continue

                lx, ly = data["left"][i] // 2, data["top"][i] // 2
                lw, lh = data["width"][i] // 2, data["height"][i] // 2

                key = (data["block_num"][i], data["par_num"][i])
                
                if key not in paragraphs:
                    paragraphs[key] = {"lines": {}, "full_box": [lx, ly, lx+lw, ly+lh]}
                
                l_key = data["line_num"][i]
                if l_key not in paragraphs[key]["lines"]: paragraphs[key]["lines"][l_key] = []
                paragraphs[key]["lines"][l_key].append((lx, txt))
                
                # Update paragraph bounding box
                paragraphs[key]["full_box"][0] = min(paragraphs[key]["full_box"][0], lx)
                paragraphs[key]["full_box"][1] = min(paragraphs[key]["full_box"][1], ly)
                paragraphs[key]["full_box"][2] = max(paragraphs[key]["full_box"][2], lx+lw)
                paragraphs[key]["full_box"][3] = max(paragraphs[key]["full_box"][3], ly+lh)

            sorted_pars = sorted(paragraphs.items(), key=lambda x: x[1]["full_box"][1])

            for _, pdata in sorted_pars:
                p_lines = []
                for l_idx in sorted(pdata["lines"].keys()):
                    line_txt = " ".join(word for x, word in sorted(pdata["lines"][l_idx]))
                    p_lines.append(line_txt)
                
                full_text = " ".join(p_lines)
                if len(full_text.strip()) > 2:
                    self.detected_data.append({"text": full_text})
                    text_boxes.append(pdata["full_box"])

            # Image detection
            edges = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 100, 200)
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
            dilated = cv2.dilate(edges, kernel, iterations=1)
            contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            img_idx = 1
            for c in contours:
                x, y, w, h = cv2.boundingRect(c)
                if (w*h) < 6000 or (w*h) > (img.shape[0]*img.shape[1]*0.9): continue
                is_text = any(x < bx2 and x+w > bx1 and y < by2 and y+h > by1 for bx1, by1, bx2, by2 in text_boxes)
                if not is_text:
                    self.detected_data.append({"image": f"Visual Element {img_idx}"})
                    img_idx += 1

            self.build_form()
            self.status.config(text=f"Found {len(self.detected_data)} groups", fg="#00ff00")
            self.export_btn.config(state="normal", bg="#4CAF50", fg="white")

        except Exception as e:
            messagebox.showerror("Error", str(e))

    def build_form(self):
        for w in self.form.winfo_children(): w.destroy()
        self.entries = {}

        tk.Label(self.form, text="MAGAZINE CONTENT (EDITABLE)", bg="#111", fg="#e2b127", font=("Arial", 11, "bold")).pack(pady=15)

        for i, item in enumerate(self.detected_data):
            box = tk.Frame(self.form, bg="#1a1a1a", padx=10, pady=10)
            box.pack(fill="x", padx=10, pady=5)

            if "text" in item:
                hint_text = item["text"]
                
                txt_area = tk.Text(box, font=("Arial", 10), bg="#222", fg="gray50", height=4, 
                                   insertbackground="white", borderwidth=0, padx=8, pady=8)
                txt_area.pack(fill="x")
                txt_area.insert("1.0", hint_text)

                # Placeholder Logic
                def on_focus_in(event, widget=txt_area, hint=hint_text):
                    if widget.get("1.0", "end-1c") == hint:
                        widget.delete("1.0", "end")
                        widget.config(fg="white")

                def on_focus_out(event, widget=txt_area, hint=hint_text):
                    if not widget.get("1.0", "end-1c").strip():
                        widget.insert("1.0", hint)
                        widget.config(fg="gray50")

                txt_area.bind("<FocusIn>", on_focus_in)
                txt_area.bind("<FocusOut>", on_focus_out)
                self.entries[i] = {"widget": txt_area, "hint": hint_text}
            
            elif "image" in item:
                lbl = tk.Label(box, text=item["image"], bg="#1a1a1a", fg="#ffcc66", font=("Arial", 10, "italic"))
                lbl.pack(side="left")
                btn = tk.Button(box, text="Link New Image", command=lambda idx=i: self.browse_image(idx), bg="#333", fg="white")
                btn.pack(side="right")
                self.entries[i] = None

    def browse_image(self, idx):
        p = filedialog.askopenfilename()
        if p: self.detected_data[idx]["replacement"] = p

    def export_json(self):  # Keeping the name so you don't have to change the button command
        ai_instructions = []
        
        for i, item in enumerate(self.detected_data):
            if "text" in item:
                original = item["text"]
                # Get user input from the text box
                user_input = self.entries[i]["widget"].get("1.0", "end-1c").strip()
                
                # Only add to prompt if the text was actually edited
                if user_input and user_input != self.entries[i]["hint"]:
                    prompt_line = f'ORIGINAL TEXT: "{original}"\nREPLACE WITH: "{user_input}"\n'
                    ai_instructions.append(prompt_line)
            
            elif "image" in item:
                if "replacement" in item:
                    prompt_line = f'ORIGINAL IMAGE: "{item["image"]}"\nREPLACE WITH FILE: "{item["replacement"]}"\n'
                    ai_instructions.append(prompt_line)

        if not ai_instructions:
            messagebox.showwarning("No Changes", "No edits were detected to export.")
            return

        # Final string assembly
        full_prompt = "--- AI EDITING INSTRUCTIONS ---\n\n"
        full_prompt += "\n".join(ai_instructions)

        # Save as a Text File
        save_path = filedialog.asksaveasfilename(defaultextension=".txt", 
                                                filetypes=[("Text files", "*.txt")])
        if save_path:
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(full_prompt)
            messagebox.showinfo("Exported", "AI Prompt saved as text file.")
        final_data = []
        ai_instructions = []
        
        for i, item in enumerate(self.detected_data):
            if "text" in item:
                original = item["text"]
                # Get the user input from the text widget
                user_input = self.entries[i]["widget"].get("1.0", "end-1c").strip()
                
                # Logic: If the user changed the text, create the "REPLACE" prompt
                if user_input and user_input != self.entries[i]["hint"]:
                    prompt_line = f'ORIGINAL TEXT: "{original}" REPLACE WITH: "{user_input}"'
                    ai_instructions.append(prompt_line)
                    final_data.append({
                        "type": "paragraph",
                        "original": original,
                        "replacement": user_input,
                        "prompt": prompt_line
                    })
                else:
                    final_data.append({"type": "paragraph", "content": "No change requested"})
            
            elif "image" in item:
                img_path = item.get("replacement", "No path provided")
                final_data.append({"type": "image", "label": item["image"], "path": img_path})

        # Combine instructions into one big AI prompt block
        full_ai_prompt = "INSTRUCTION: Update the magazine layout following these changes:\n" + "\n".join(ai_instructions)

        # Save to file
        save_path = filedialog.asksaveasfilename(defaultextension=".json", 
                                                filetypes=[("JSON files", "*.json")])
        if save_path:
            output_payload = {
                "ai_prompt_summary": full_ai_prompt,
                "structured_data": final_data
            }
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(output_payload, f, indent=4)
            messagebox.showinfo("Exported", "AI Prompt and JSON saved successfully")
        final = []
        for i, item in enumerate(self.detected_data):
            if "text" in item:
                val = self.entries[i]["widget"].get("1.0", "end-1c").strip()
                # If user didn't change it, we export the hint or empty depending on preference
                if val == self.entries[i]["hint"]: val = "" 
                final.append({"type": "paragraph", "content": val})
            else:
                final.append({"type": "image", "label": item["image"], "path": item.get("replacement", "")})

        save_path = filedialog.asksaveasfilename(defaultextension=".json")
        if save_path:
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(final, f, indent=4)
            messagebox.showinfo("Exported", "Saved successfully")

if __name__ == "__main__":
    root = tk.Tk()
    app = UniversalMagazineEditor(root)
    root.mainloop()