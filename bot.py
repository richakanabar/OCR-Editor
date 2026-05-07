import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk, ImageDraw, ImageFont
import pytesseract
import cv2
import os

class GreatLearningEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Certificate Editor Pro")
        self.root.geometry("1300x900")
        self.root.configure(bg="#0f0f0f")
        
        self.detected_data = []
        self.cv_img = None
        self.current_q_index = 0
        self.setup_tesseract()
        self.build_layout()

    def setup_tesseract(self):
        paths = [r"C:\Program Files\Tesseract-OCR\tesseract.exe", r"/usr/bin/tesseract"]
        for p in paths:
            if os.path.exists(p):
                pytesseract.pytesseract.tesseract_cmd = p
                break

    def build_layout(self):
        main = tk.PanedWindow(self.root, orient="horizontal", bg="#1a1a1a", sashwidth=4)
        main.pack(fill="both", expand=True)

        # LEFT PANEL
        left = tk.Frame(main, bg="black")
        main.add(left, width=850)
        toolbar = tk.Frame(left, bg="#111", pady=10)
        toolbar.pack(fill="x")
        tk.Button(toolbar, text="UPLOAD CERTIFICATE", command=self.load_and_scan, bg="#e2b127", font=("Arial", 10, "bold")).pack(side="left", padx=10)
        self.export_btn = tk.Button(toolbar, text="DOWNLOAD", command=self.export_final_image, state="disabled", bg="#333", fg="#888", font=("Arial", 10, "bold")).pack(side="left", padx=10)
        self.preview_canvas = tk.Canvas(left, bg="#0a0a0a", highlightthickness=0)
        self.preview_canvas.pack(fill="both", expand=True)

        # RIGHT PANEL (Chatbot)
        right = tk.Frame(main, bg="#111")
        main.add(right, width=450)
        self.chat_container = tk.Frame(right, bg="#111")
        self.chat_container.pack(fill="both", expand=True, padx=20, pady=20)

    def load_and_scan(self):
        path = filedialog.askopenfilename()
        if not path: return
        self.cv_img = cv2.imread(path)
        self.detected_data = []
        self.current_q_index = 0
        
        try:
            # 1. DETECT TEXT
            d = pytesseract.image_to_data(self.cv_img, output_type=pytesseract.Output.DICT)
            paragraphs = {}
            for i in range(len(d["text"])):
                if int(float(d["conf"][i])) < 40 or not d["text"][i].strip(): continue
                p_id = f"b{d['block_num'][i]}_p{d['par_num'][i]}"
                if p_id not in paragraphs:
                    paragraphs[p_id] = {"text": [], "box": [d["left"][i], d["top"][i], d["left"][i]+d["width"][i], d["top"][i]+d["height"][i]]}
                paragraphs[p_id]["text"].append(d["text"][i])
                paragraphs[p_id]["box"] = [min(paragraphs[p_id]["box"][0], d["left"][i]), min(paragraphs[p_id]["box"][1], d["top"][i]),
                                          max(paragraphs[p_id]["box"][2], d["left"][i]+d["width"][i]), max(paragraphs[p_id]["box"][3], d["top"][i]+d["height"][i])]
            
            for p in paragraphs.values():
                self.detected_data.append({"type": "text", "content": " ".join(p["text"]), "box": p["box"]})

            # 2. DETECT LOGOS (Filter out edge borders)
            h, w, _ = self.cv_img.shape
            gray = cv2.cvtColor(self.cv_img, cv2.COLOR_BGR2GRAY)
            cnts, _ = cv2.findContours(cv2.Canny(gray, 50, 150), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in cnts:
                x, y, gw, gh = cv2.boundingRect(c)
                # Ignore things touching the edges (Borders)
                if x < 20 or y < 20 or (x+gw) > w-20 or (y+gh) > h-20: continue
                if 50 < gw < 500 and 30 < gh < 500:
                    if not any(x < b["box"][2] and x+gw > b["box"][0] and y < b["box"][3] and y+gh > b["box"][1] for b in self.detected_data):
                        self.detected_data.append({"type": "image", "box": [x, y, x+gw, y+gh]})

            self.show_preview()
            self.ask_next_question()
        except Exception as e: messagebox.showerror("Error", str(e))

    def show_preview(self):
        pil_img = Image.fromarray(cv2.cvtColor(self.cv_img, cv2.COLOR_BGR2RGB))
        cw, ch = 800, 800
        scale = min(cw/pil_img.width, ch/pil_img.height)
        resized = pil_img.resize((int(pil_img.width*scale), int(pil_img.height*scale)))
        self.tk_img = ImageTk.PhotoImage(resized)
        self.preview_canvas.create_image(400, 400, image=self.tk_img)
        # Enable the button explicitly
        for widget in self.root.winfo_children():
            if isinstance(widget, tk.PanedWindow):
                for sub in widget.winfo_children():
                    for t in sub.winfo_children():
                        if isinstance(t, tk.Frame):
                            for b in t.winfo_children():
                                if "DOWNLOAD" in b.cget("text"): 
                                    b.config(state="normal", bg="#4CAF50", fg="white")

    def ask_next_question(self):
        for w in self.chat_container.winfo_children(): w.destroy()
        if self.current_q_index >= len(self.detected_data):
            tk.Label(self.chat_container, text="✅ Ready to Download!", fg="#00ff00", bg="#111", font=("Arial", 12)).pack(pady=40)
            return

        item = self.detected_data[self.current_q_index]
        bubble = tk.Frame(self.chat_container, bg="#1a1a1a", padx=10, pady=10)
        bubble.pack(fill="x", pady=5)

        if item["type"] == "text":
            tk.Label(bubble, text="Edit Text:", fg="#e2b127", bg="#1a1a1a").pack(anchor="w")
            editor = tk.Text(self.chat_container, height=3, bg="#222", fg="white")
            editor.pack(fill="x")
            editor.insert("1.0", item["content"])
            tk.Button(self.chat_container, text="Save", command=lambda: self.save(editor.get("1.0", "end-1c"))).pack(pady=5)
        else:
            tk.Label(bubble, text="Image/Logo Detected", fg="#00ccff", bg="#1a1a1a").pack()
            tk.Button(self.chat_container, text="Replace Logo", command=self.replace_img).pack(fill="x", pady=2)
            tk.Button(self.chat_container, text="Keep Original", command=self.skip).pack(fill="x")

    def save(self, val):
        if val.strip() != self.detected_data[self.current_q_index]["content"]:
            self.detected_data[self.current_q_index]["user_update"] = val
        self.current_q_index += 1
        self.ask_next_question()

    def replace_img(self):
        p = filedialog.askopenfilename()
        if p: self.detected_data[self.current_q_index]["new_image"] = p
        self.current_q_index += 1
        self.ask_next_question()

    def skip(self):
        self.current_q_index += 1
        self.ask_next_question()

    def export_final_image(self):
        if self.cv_img is None: return
        final = Image.fromarray(cv2.cvtColor(self.cv_img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(final)
        
        for item in self.detected_data:
            x1, y1, x2, y2 = item["box"]
            box_w = x2 - x1
            box_h = y2 - y1

            # 1. IMAGE LOGIC: Only touch if replacement provided
            if item["type"] == "image" and "new_image" in item:
                new_gfx = Image.open(item["new_image"]).convert("RGBA").resize((box_w, box_h))
                final.paste(new_gfx, (x1, y1), new_gfx if new_gfx.mode == 'RGBA' else None)
            
            # 2. TEXT LOGIC: Preserve new lines
            elif item["type"] == "text" and "user_update" in item:
                # Sample background color slightly outside the box to be safe
                bg = final.getpixel(((x1+x2)//2, max(0, y1-5))) 
                draw.rectangle([x1, y1, x2, y2], fill=bg)
                
                # Split text into lines (e.g., "Presented to" and "Richa Kanabar")
                lines = item["user_update"].split('\n')
                num_lines = len(lines)
                
                # Calculate height per line
                line_spacing = box_h / max(1, num_lines)
                f_size = int(line_spacing * 0.75) # 75% of line height for font
                
                try:
                    font = ImageFont.truetype("arialbd.ttf", f_size)
                except:
                    font = ImageFont.load_default()

                # Draw each line separately to keep the "Presented to" above the Name
                for i, line in enumerate(lines):
                    # Calculate vertical center for this specific line
                    line_y_center = y1 + (i * line_spacing) + (line_spacing / 2)
                    
                    # Determine text color (Name is blue on this cert, others are black)
                    # We detect if the line looks like a Name (longer/capitalized) or just use blue for the 2nd line
                    text_color = (30, 80, 180) if (num_lines > 1 and i == 1) or ("Richa" in line) else (0, 0, 0)
                    
                    # Draw centered horizontally
                    draw.text(
                        ((x1 + x2) // 2, line_y_center), 
                        line.strip(), 
                        fill=text_color, 
                        font=font, 
                        anchor="mm" # "mm" means Middle of text at Middle of coordinate
                    )

        save_p = filedialog.asksaveasfilename(defaultextension=".png")
        if save_p: 
            final.save(save_p)
            messagebox.showinfo("Success", "Lines preserved and centered!")
        final = Image.fromarray(cv2.cvtColor(self.cv_img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(final)
        
        for item in self.detected_data:
            x1, y1, x2, y2 = item["box"]
            # 1. IMAGE LOGIC: Only touch if "new_image" exists
            if item["type"] == "image" and "new_image" in item:
                new_gfx = Image.open(item["new_image"]).convert("RGBA").resize((x2-x1, y2-y1))
                final.paste(new_gfx, (x1, y1), new_gfx if new_gfx.mode == 'RGBA' else None)
            
            # 2. TEXT LOGIC: Only touch if "user_update" exists
            elif item["type"] == "text" and "user_update" in item:
                # Clean original area
                bg = final.getpixel(((x1+x2)//2, y1-5)) # Sample background above text
                draw.rectangle([x1, y1, x2, y2], fill=bg)
                
                f_size = int((y2-y1) * 0.8)
                try: font = ImageFont.truetype("arialbd.ttf", f_size)
                except: font = ImageFont.load_default()
                
                # CENTER THE TEXT (ms = Middle baseline)
                draw.text(((x1+x2)//2, y2), item["user_update"], fill=(30, 80, 180), font=font, anchor="ms")

        save_p = filedialog.asksaveasfilename(defaultextension=".png")
        if save_p: final.save(save_p); messagebox.showinfo("Done", "Saved!")

if __name__ == "__main__":
    root = tk.Tk(); app = GreatLearningEditor(root); root.mainloop()