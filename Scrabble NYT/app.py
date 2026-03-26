from flask import Flask, request, jsonify
import os
import json 

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)

# ==========================================
# 1. EASILY ACCESSIBLE SCORING DICTIONARY
# ==========================================
# NYT Crossplay values differ from Scrabble. Edit these as needed.
LETTER_VALUES = {
    'A': 1, 'B': 4, 'C': 3, 'D': 2, 'E': 1, 'F': 4, 'G': 3, 'H': 3, 'I': 1, 'J': 10,
    'K': 5, 'L': 2, 'M': 3, 'N': 1, 'O': 1, 'P': 4, 'Q': 10, 'R': 1, 'S': 1, 'T': 1,
    'U': 2, 'V': 5, 'W': 6, 'X': 8, 'Y': 5, 'Z': 10
}

# ==========================================
# 2. TRIE & COMBINATORICS ENGINE
# ==========================================
class TrieNode:
    def __init__(self):
        self.children = {}
        self.is_word = False

class SolverEngine:
    def __init__(self):
        self.root = TrieNode()
        self.load_dictionary(os.path.join(BASE_DIR, 'dictionary.txt'))

    def load_dictionary(self, filepath):
        if not os.path.exists(filepath):
            print(f"WARNING: {filepath} not found. Moves won't calculate without it.")
            return
        print("Loading dictionary into Trie...")
        with open(filepath, 'r') as f:
            for line in f:
                word = line.strip().upper()
                self.add_word(word)
        print("Dictionary loaded!")

    def add_word(self, word):
        node = self.root
        for char in word:
            if char not in node.children:
                node.children[char] = TrieNode()
            node = node.children[char]
        node.is_word = True


    def is_valid_word(self, word):
        """Checks if a complete word exists in the Trie."""
        node = self.root
        for char in word:
            if char not in node.children:
                return False
            node = node.children[char]
        return node.is_word

    def is_board_empty(self, board_state):
        """Checks if this is the very first move of the game."""
        for r in range(15):
            for c in range(15):
                if board_state[r][c]['letter'] != "":
                    return False
        return True

    def get_anchors(self, board_state):
        """Finds all empty squares adjacent to an occupied square."""
        if self.is_board_empty(board_state):
            return [(7, 7)] # Center square is the only anchor on turn 1

        anchors = []
        for r in range(15):
            for c in range(15):
                if board_state[r][c]['letter'] == "":
                    # Check up, down, left, right for any letters
                    neighbors = []
                    if r > 0: neighbors.append(board_state[r-1][c]['letter'])
                    if r < 14: neighbors.append(board_state[r+1][c]['letter'])
                    if c > 0: neighbors.append(board_state[r][c-1]['letter'])
                    if c < 14: neighbors.append(board_state[r][c+1]['letter'])
                    
                    # If any neighbor is NOT an empty string, this is an anchor
                    if any(n != "" for n in neighbors):
                        anchors.append((r, c))
        return anchors

    def get_cross_checks(self, board_state):
        """Calculates valid letters for every empty square based on vertical words."""
        alphabet = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ')
        cross_checks = [[alphabet.copy() for _ in range(15)] for _ in range(15)]
        
        for r in range(15):
            for c in range(15):
                if board_state[r][c]['letter'] == "":
                    up_str = ""
                    curr_r = r - 1
                    while curr_r >= 0 and board_state[curr_r][c]['letter'] != "":
                        up_str = board_state[curr_r][c]['letter'] + up_str
                        curr_r -= 1
                    
                    down_str = ""
                    curr_r = r + 1
                    while curr_r <= 14 and board_state[curr_r][c]['letter'] != "":
                        down_str += board_state[curr_r][c]['letter']
                        curr_r += 1
                    
                    if up_str == "" and down_str == "":
                        continue 
                        
                    valid_letters = set()
                    for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                        # Force upper() here just in case a lowercase blank is on the board
                        test_word = up_str.upper() + letter + down_str.upper()
                        if self.is_valid_word(test_word):
                            valid_letters.add(letter)
                            
                    cross_checks[r][c] = valid_letters
                    
        return cross_checks
                    
        return cross_checks
    def transpose_board(self, board_state):
        """Swaps rows and columns so we can use horizontal logic for vertical moves."""
        new_board = [[{"letter": "", "mult": "normal"} for _ in range(15)] for _ in range(15)]
        for r in range(15):
            for c in range(15):
                new_board[c][r] = board_state[r][c]
        return new_board

    def left_part(self, partial_word, node, limit, anchor_r, anchor_c, rack, cross_checks, board_state, valid_moves, is_vertical):
        """Recursively builds prefixes to the left of an anchor using the rack."""
        self.extend_right(partial_word, node, anchor_r, anchor_c, anchor_r, anchor_c, rack, cross_checks, board_state, valid_moves, is_vertical)
        
        if limit > 0:
            for char in list(set(rack)): 
                if char == '*':
                    # If it's a blank, try EVERY valid child letter in the Trie
                    for blank_char in node.children:
                        new_rack = rack.replace('*', "", 1)
                        # Append the blank as a lowercase letter!
                        self.left_part(partial_word + blank_char.lower(), node.children[blank_char], limit - 1, anchor_r, anchor_c, new_rack, cross_checks, board_state, valid_moves, is_vertical)
                else:
                    if char in node.children:
                        new_rack = rack.replace(char, "", 1)
                        self.left_part(partial_word + char, node.children[char], limit - 1, anchor_r, anchor_c, new_rack, cross_checks, board_state, valid_moves, is_vertical)

    def extend_right(self, partial_word, node, r, c, anchor_r, anchor_c, rack, cross_checks, board_state, valid_moves, is_vertical):
        """Recursively builds suffixes to the right, absorbing board letters and checking cross-checks."""
        if c > 14:
            if node.is_word and c > anchor_c and len(partial_word) > 1:
                start_c = c - len(partial_word)
                valid_moves.append({"word": partial_word, "row": start_c if is_vertical else r, "col": r if is_vertical else start_c, "dir": "Vertical" if is_vertical else "Horizontal"})
            return

        if board_state[r][c]['letter'] == "":
            if node.is_word and c > anchor_c and len(partial_word) > 1:
                start_c = c - len(partial_word)
                valid_moves.append({"word": partial_word, "row": start_c if is_vertical else r, "col": r if is_vertical else start_c, "dir": "Vertical" if is_vertical else "Horizontal"})

            for char in list(set(rack)):
                if char == '*':
                    # If it's a blank, try every child that satisfies the cross_check
                    for blank_char in node.children:
                        if blank_char in cross_checks[r][c]:
                            new_rack = rack.replace('*', "", 1)
                            self.extend_right(partial_word + blank_char.lower(), node.children[blank_char], r, c + 1, anchor_r, anchor_c, new_rack, cross_checks, board_state, valid_moves, is_vertical)
                else:
                    if char in node.children and char in cross_checks[r][c]:
                        new_rack = rack.replace(char, "", 1)
                        self.extend_right(partial_word + char, node.children[char], r, c + 1, anchor_r, anchor_c, new_rack, cross_checks, board_state, valid_moves, is_vertical)
        else:
            existing_char = board_state[r][c]['letter']
            # Convert to uppercase just in case we are absorbing a lowercase blank already on the board
            search_char = existing_char.upper() 
            if search_char in node.children:
                self.extend_right(partial_word + existing_char, node.children[search_char], r, c + 1, anchor_r, anchor_c, rack, cross_checks, board_state, valid_moves, is_vertical)

    def generate_moves(self, board_state, rack, cross_checks, anchors, valid_moves, is_vertical=False):
        """The main loop that tests every anchor."""
        for r, c in anchors:
            if c > 0 and board_state[r][c-1]['letter'] != "":
                left_str = ""
                curr_c = c - 1
                while curr_c >= 0 and board_state[r][curr_c]['letter'] != "":
                    left_str = board_state[r][curr_c]['letter'] + left_str
                    curr_c -= 1
                
                node = self.root
                valid = True
                for char in left_str:
                    search_char = char.upper() # Handle blanks seamlessly
                    if search_char in node.children:
                        node = node.children[search_char]
                    else:
                        valid = False
                        break
                if valid:
                    self.extend_right(left_str, node, r, c, r, c, rack, cross_checks, board_state, valid_moves, is_vertical)
            else:
                limit = 0
                curr_c = c - 1
                while curr_c >= 0 and board_state[r][curr_c]['letter'] == "" and (r, curr_c) not in anchors:
                    limit += 1
                    curr_c -= 1

                self.left_part("", self.root, limit, r, c, rack, cross_checks, board_state, valid_moves, is_vertical)

    def calculate_score(self, word, start_r, start_c, direction, board_state):
        main_word_score = 0
        main_word_multiplier = 1
        tiles_placed_from_rack = 0
        cross_words_score = 0

        for i, char in enumerate(word):
            r = start_r + i if direction == "Vertical" else start_r
            c = start_c if direction == "Vertical" else start_c + i
            
            cell = board_state[r][c]
            
            # Lowercase letters represent 0-point blanks!
            is_blank = char.islower()
            actual_char = char.upper()
            letter_val = 0 if is_blank else LETTER_VALUES.get(actual_char, 0)

            # If the cell is empty, we placed this tile from the rack
            if cell['letter'] == "":
                tiles_placed_from_rack += 1
                mult = cell['mult']
                
                # 1. Calculate the base tile score with Letter Multipliers
                tile_score = letter_val
                if mult == "TL":
                    tile_score *= 3
                elif mult == "DL":
                    tile_score *= 2
                    
                main_word_score += tile_score
                    
                # 2. Track Word Multipliers for the main word
                if mult == "TW":
                    main_word_multiplier *= 3
                elif mult == "DW":
                    main_word_multiplier *= 2
                    
                # ---------------------------------------------------
                # 3. CROSS-WORD LOGIC (The Missing Piece!)
                # ---------------------------------------------------
                cross_score = 0
                has_cross_word = False
                
                if direction == "Horizontal":
                    # Look UP
                    up_r = r - 1
                    while up_r >= 0 and board_state[up_r][c]['letter'] != "":
                        board_char = board_state[up_r][c]['letter']
                        cross_score += 0 if board_char.islower() else LETTER_VALUES.get(board_char.upper(), 0)
                        has_cross_word = True
                        up_r -= 1
                    # Look DOWN
                    down_r = r + 1
                    while down_r <= 14 and board_state[down_r][c]['letter'] != "":
                        board_char = board_state[down_r][c]['letter']
                        cross_score += 0 if board_char.islower() else LETTER_VALUES.get(board_char.upper(), 0)
                        has_cross_word = True
                        down_r += 1
                else: # Vertical
                    # Look LEFT
                    left_c = c - 1
                    while left_c >= 0 and board_state[r][left_c]['letter'] != "":
                        board_char = board_state[r][left_c]['letter']
                        cross_score += 0 if board_char.islower() else LETTER_VALUES.get(board_char.upper(), 0)
                        has_cross_word = True
                        left_c -= 1
                    # Look RIGHT
                    right_c = c + 1
                    while right_c <= 14 and board_state[r][right_c]['letter'] != "":
                        board_char = board_state[r][right_c]['letter']
                        cross_score += 0 if board_char.islower() else LETTER_VALUES.get(board_char.upper(), 0)
                        has_cross_word = True
                        right_c += 1
                        
                # If a side-word was formed, add the new tile's score to it,
                # apply any word multipliers under the new tile, and add it to the total!
                if has_cross_word:
                    cross_score += tile_score
                    if mult == "TW":
                        cross_score *= 3
                    elif mult == "DW":
                        cross_score *= 2
                    
                    cross_words_score += cross_score

            else:
                # Tile was already on the board -> Base points only, NO multipliers
                board_is_blank = cell['letter'].islower()
                main_word_score += 0 if board_is_blank else LETTER_VALUES.get(cell['letter'].upper(), 0)

        # 4. Final Math
        total_score = (main_word_score * main_word_multiplier) + cross_words_score
        
        # Bingo Bonus!
        if tiles_placed_from_rack == 7:
            total_score += 35 
            
        return total_score
    
    def find_top_moves(self, board_state, rack):
        valid_moves = []
        
        # 1. Find Horizontal Moves
        anchors = self.get_anchors(board_state)
        cross_checks = self.get_cross_checks(board_state)
        self.generate_moves(board_state, rack, cross_checks, anchors, valid_moves, is_vertical=False)
        
        # 2. Find Vertical Moves (By faking a rotated board!)
        t_board = self.transpose_board(board_state)
        v_anchors = self.get_anchors(t_board)
        v_cross_checks = self.get_cross_checks(t_board)
        self.generate_moves(t_board, rack, v_cross_checks, v_anchors, valid_moves, is_vertical=True)
        
        # 3. Clean up duplicates
        unique_moves = {f"{m['word']}-{m['row']}-{m['col']}-{m['dir']}": m for m in valid_moves}.values()
        final_moves = list(unique_moves)
        
       # --- THE REAL SCORING MATH ---
        for m in final_moves:
            m['score'] = self.calculate_score(m['word'], m['row'], m['col'], m['dir'], board_state)
            
        final_moves.sort(key=lambda x: x['score'], reverse=True)
        return final_moves[:10]
    

solver = SolverEngine()

# ==========================================
# 3. WEB SERVER ROUTING
# ==========================================
@app.route('/')
def home():
    # We added encoding='utf-8' so Python knows how to read the star!
    with open(os.path.join(BASE_DIR, 'index.html'), 'r', encoding='utf-8') as file:
        return file.read()
    
@app.route('/solve', methods=['POST'])
def solve():
    data = request.json
    board = data.get('board')
    rack = data.get('rack', '').upper()
    
    top_moves = solver.find_top_moves(board, rack)
    return jsonify(top_moves)
@app.route('/save', methods=['POST'])
def save_game():
    data = request.json
    # Grab the name sent from the browser, default to "savegame" if empty
    save_name = data.get('save_name', 'savegame')
    
    # Clean it up so it's a valid Windows filename
    safe_name = "".join(c for c in save_name if c.isalnum() or c in (' ', '_', '-')).strip()
    if not safe_name: 
        safe_name = "savegame"
        
    save_path = os.path.join(BASE_DIR, f'{safe_name}.json')
    with open(save_path, 'w', encoding='utf-8') as f:
        json.dump(data, f)
    return jsonify({"status": f"Game saved as {safe_name}!"})

@app.route('/load', methods=['GET'])
def load_game():
    # Grab the name from the browser request
    save_name = request.args.get('save_name', 'savegame')
    safe_name = "".join(c for c in save_name if c.isalnum() or c in (' ', '_', '-')).strip()
    
    save_path = os.path.join(BASE_DIR, f'{safe_name}.json')
    if not os.path.exists(save_path):
        return jsonify({"error": "No save file found with that name."}), 404

    with open(save_path, 'r', encoding='utf-8') as f:
        return jsonify(json.load(f))
if __name__ == '__main__':
    print("Starting local server... Open Google Chrome to http://127.0.0.1:5000")
    app.run(debug=True, port=5000)