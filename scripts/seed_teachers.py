"""Seed realistic demo teachers across major Indian cities.

Creates, for every city below, ``--per-city`` teachers (default 30), each with:
  * a user account that cannot log in (placeholder password hash),
  * student + teacher roles,
  * a teacher profile placed in a real locality of the city (lat/lng),
    with experience, teaching mode, verification, rating and reviews count,
  * one or two published skill listings in a seeded category.

The data is generated from a fixed random seed per city, so running the script
again creates nothing new (accounts are matched by e-mail). Every seeded account
uses the reserved ``.example`` e-mail domain, so they are easy to find and remove:

    python scripts/seed_teachers.py              # seed (skips existing)
    python scripts/seed_teachers.py --dry-run    # print counts, write nothing
    python scripts/seed_teachers.py --reset      # delete seeded teachers, then seed
    python scripts/seed_teachers.py --delete     # only delete seeded teachers

The target database comes from DB_CONNECTION / DATABASE_URL (or .env), the same
as the API. Run ``alembic upgrade head`` against it first.
"""
from __future__ import annotations

import argparse
import os
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
os.chdir(ROOT)  # so settings pick up the backend's .env

from sqlalchemy import inspect  # noqa: E402

from src.category.controllers import seed_categories  # noqa: E402
from src.category.models import CategoryModel  # noqa: E402
from src.profile.models import StudentProfileModel, TeacherProfileModel  # noqa: E402,F401
from src.requests.models import LearningRequestModel  # noqa: E402
from src.roles.models import RoleModel, UserRoleModel  # noqa: E402
from src.skills.models import SkillListingModel  # noqa: E402
from src.users.models import UserModel  # noqa: E402
from src.utils.db import get_engine, get_session  # noqa: E402

SEED_EMAIL_DOMAIN = "seed.findnseekh.example"
# Not an Argon2 hash: verify_password() never matches it, so nobody can sign in.
NO_LOGIN_PASSWORD_HASH = "!seeded-demo-account-no-login"
BASE_SEED = 20261216

# ---------------------------------------------------------------------------
# Names by region
# ---------------------------------------------------------------------------
NAMES = {
    "north": (
        ["Aarav", "Ananya", "Rohan", "Priya", "Karan", "Neha", "Arjun", "Simran", "Vikram", "Pooja",
         "Rahul", "Sneha", "Aditya", "Kavya", "Manish", "Ritu", "Saurabh", "Isha", "Nikhil", "Divya",
         "Gaurav", "Shruti", "Harsh", "Megha", "Ankit", "Tanvi", "Varun", "Nidhi", "Abhishek", "Pallavi"],
        ["Sharma", "Verma", "Gupta", "Singh", "Malhotra", "Kapoor", "Chauhan", "Agarwal", "Saxena", "Mishra",
         "Tiwari", "Bhatia", "Arora", "Khanna", "Srivastava", "Pandey", "Yadav", "Sethi", "Ahuja", "Bajaj"],
    ),
    "uttarakhand": (
        ["Ayush", "Shivani", "Deepak", "Kritika", "Mohit", "Bhawna", "Pankaj", "Ekta", "Himanshu", "Garima",
         "Ashish", "Neelam", "Tarun", "Jyoti", "Sumit", "Preeti", "Rajat", "Kirti", "Lalit", "Anjali"],
        ["Rawat", "Negi", "Bisht", "Joshi", "Pant", "Bhandari", "Thapliyal", "Nautiyal", "Uniyal", "Rana",
         "Gusain", "Semwal", "Dobhal", "Kandari"],
    ),
    "central": (
        ["Aman", "Shreya", "Ritesh", "Aditi", "Vivek", "Mansi", "Anurag", "Payal", "Sachin", "Komal",
         "Utkarsh", "Rashmi", "Shubham", "Sonal", "Prateek", "Ayushi", "Devendra", "Khushboo", "Mayank", "Richa"],
        ["Jain", "Tiwari", "Dubey", "Chouhan", "Agrawal", "Soni", "Rathore", "Dixit", "Shukla", "Trivedi",
         "Mishra", "Patel", "Sharma", "Vyas", "Kushwaha"],
    ),
    "maharashtra": (
        ["Aditya", "Sakshi", "Omkar", "Gauri", "Pranav", "Rutuja", "Siddharth", "Mrunal", "Tejas", "Ketaki",
         "Aniket", "Shravani", "Chinmay", "Prajakta", "Yash", "Ishani", "Sameer", "Aarti", "Saurabh", "Madhura"],
        ["Deshpande", "Kulkarni", "Patil", "Joshi", "Gokhale", "Pawar", "Shinde", "Jadhav", "Apte", "Bhosale",
         "Kale", "Deshmukh", "More", "Naik", "Sawant", "Phadke", "Rane", "Karandikar"],
    ),
    "gujarat": (
        ["Hardik", "Krupa", "Jay", "Dhruvi", "Parth", "Hetal", "Chirag", "Riddhi", "Nirav", "Khushi",
         "Mihir", "Foram", "Kunal", "Bhavna", "Harsh", "Janvi", "Ronak", "Devanshi", "Darshan", "Nisha"],
        ["Patel", "Shah", "Mehta", "Desai", "Joshi", "Trivedi", "Parikh", "Bhatt", "Modi", "Thakkar",
         "Vyas", "Pandya", "Dave", "Gandhi", "Solanki"],
    ),
    "karnataka": (
        ["Arun", "Deepa", "Kiran", "Lakshmi", "Prakash", "Shwetha", "Raghav", "Sahana", "Vinay", "Meghana",
         "Suhas", "Bhavya", "Nandan", "Pooja", "Rakesh", "Spoorthi", "Abhay", "Keerthi", "Darshan", "Ananya"],
        ["Rao", "Hegde", "Shetty", "Gowda", "Bhat", "Kamath", "Nayak", "Kulkarni", "Murthy", "Prasad",
         "Acharya", "Pai", "Shenoy", "Karanth"],
    ),
    "tamil": (
        ["Karthik", "Divya", "Arvind", "Priya", "Senthil", "Lakshmi", "Vignesh", "Swathi", "Hari", "Nithya",
         "Prakash", "Janani", "Rajesh", "Keerthana", "Sriram", "Aishwarya", "Ganesh", "Revathi", "Balaji", "Sangeetha"],
        ["Iyer", "Krishnan", "Subramanian", "Raman", "Natarajan", "Venkatesh", "Sundaram", "Rajan",
         "Chandrasekar", "Murugan", "Srinivasan", "Ramesh", "Kumar", "Iyengar"],
    ),
    "telugu": (
        ["Sai", "Sravani", "Venkat", "Harika", "Teja", "Lavanya", "Srikanth", "Bhavana", "Ravi", "Sirisha",
         "Naveen", "Mounika", "Kiran", "Anusha", "Chaitanya", "Swapna", "Vamsi", "Deepthi", "Mahesh", "Pranathi"],
        ["Reddy", "Rao", "Naidu", "Chowdary", "Varma", "Sastry", "Goud", "Raju", "Murthy", "Prasad", "Babu",
         "Kondapalli"],
    ),
    "kerala": (
        ["Arjun", "Anjali", "Vishnu", "Lakshmi", "Rahul", "Meera", "Nikhil", "Aswathy", "Akhil", "Gayathri",
         "Jithin", "Reshma", "Sreejith", "Anu", "Abhilash", "Neethu", "Tom", "Ann", "Joseph", "Maria"],
        ["Nair", "Menon", "Pillai", "Kurian", "Thomas", "Varghese", "Panicker", "Mathew", "Joseph", "Warrier",
         "Nambiar", "Kurup"],
    ),
    "bengal": (
        ["Sourav", "Ananya", "Arnab", "Riya", "Debashis", "Payel", "Sayan", "Moumita", "Abhijit", "Tania",
         "Rohit", "Sreya", "Anirban", "Ishita", "Subhajit", "Puja", "Kaustav", "Dipanwita", "Pritam", "Sohini"],
        ["Banerjee", "Chatterjee", "Mukherjee", "Ghosh", "Das", "Bose", "Sen", "Roy", "Dutta", "Chakraborty",
         "Bhattacharya", "Saha", "Mitra", "Sarkar"],
    ),
    "bihar": (
        ["Amit", "Priyanka", "Sanjay", "Swati", "Rakesh", "Smita", "Abhinav", "Rashmi", "Ashutosh", "Shalini",
         "Deepak", "Sweta", "Manoj", "Nandini", "Shashank", "Kumkum", "Ranjan", "Sonali", "Pankaj", "Anjali"],
        ["Jha", "Sinha", "Kumar", "Singh", "Prasad", "Choudhary", "Mishra", "Pandey", "Thakur", "Ojha", "Pathak"],
    ),
    "odisha": (
        ["Subham", "Lipsa", "Biswajit", "Priyanka", "Sambit", "Smita", "Abhinash", "Rashmi", "Debasis", "Sasmita",
         "Satyajit", "Sweta", "Manas", "Ipsita", "Soumya", "Archana", "Pradeep", "Monalisa", "Ashis", "Bandana"],
        ["Mohanty", "Patnaik", "Sahu", "Das", "Panda", "Nayak", "Tripathy", "Mishra", "Rath", "Behera", "Swain",
         "Dash"],
    ),
}

# Women's first names in the pools above; every other first name is a man's.
# Used to give each demo teacher a matching avatar.
FEMALE_FIRST_NAMES = {
    "Ananya", "Priya", "Neha", "Simran", "Pooja", "Sneha", "Kavya", "Ritu", "Isha", "Divya", "Megha", "Tanvi",
    "Nidhi", "Pallavi", "Shruti", "Shivani", "Kritika", "Bhawna", "Ekta", "Garima", "Neelam", "Jyoti", "Preeti",
    "Kirti", "Anjali", "Shreya", "Aditi", "Mansi", "Payal", "Komal", "Rashmi", "Sonal", "Ayushi", "Khushboo",
    "Richa", "Sakshi", "Gauri", "Rutuja", "Mrunal", "Ketaki", "Shravani", "Prajakta", "Ishani", "Aarti",
    "Madhura", "Krupa", "Dhruvi", "Hetal", "Riddhi", "Khushi", "Foram", "Bhavna", "Janvi", "Devanshi", "Nisha",
    "Deepa", "Lakshmi", "Shwetha", "Sahana", "Meghana", "Bhavya", "Spoorthi", "Keerthi", "Swathi", "Nithya",
    "Janani", "Keerthana", "Aishwarya", "Revathi", "Sangeetha", "Sravani", "Harika", "Lavanya", "Bhavana",
    "Sirisha", "Mounika", "Anusha", "Swapna", "Deepthi", "Pranathi", "Meera", "Aswathy", "Gayathri", "Reshma",
    "Anu", "Neethu", "Ann", "Maria", "Riya", "Payel", "Moumita", "Tania", "Sreya", "Ishita", "Puja",
    "Dipanwita", "Sohini", "Priyanka", "Swati", "Smita", "Shalini", "Sweta", "Nandini", "Kumkum", "Sonali",
    "Lipsa", "Sasmita", "Ipsita", "Archana", "Monalisa", "Bandana",
}


def gender_of(first_name: str) -> str:
    return "female" if first_name in FEMALE_FIRST_NAMES else "male"


# ---------------------------------------------------------------------------
# Cities, with real localities (approximate centre coordinates)
# ---------------------------------------------------------------------------
CITIES = [
    ("Delhi", "NCT of Delhi", "north", [
        ("Connaught Place", 28.6315, 77.2167), ("Lajpat Nagar", 28.5677, 77.2433), ("Dwarka", 28.5921, 77.0460),
        ("Rohini", 28.7383, 77.0822), ("Saket", 28.5245, 77.2066), ("Karol Bagh", 28.6519, 77.1909),
        ("Mayur Vihar", 28.6090, 77.2950)]),
    ("Mumbai", "Maharashtra", "maharashtra", [
        ("Andheri", 19.1136, 72.8697), ("Bandra", 19.0596, 72.8295), ("Powai", 19.1176, 72.9060),
        ("Dadar", 19.0178, 72.8478), ("Borivali", 19.2307, 72.8567), ("Colaba", 18.9067, 72.8147),
        ("Thane", 19.2183, 72.9781)]),
    ("Bengaluru", "Karnataka", "karnataka", [
        ("Indiranagar", 12.9784, 77.6408), ("Koramangala", 12.9352, 77.6245), ("Whitefield", 12.9698, 77.7500),
        ("Jayanagar", 12.9250, 77.5938), ("HSR Layout", 12.9116, 77.6474), ("Malleshwaram", 13.0031, 77.5643),
        ("Electronic City", 12.8452, 77.6602)]),
    ("Hyderabad", "Telangana", "telugu", [
        ("Banjara Hills", 17.4156, 78.4347), ("Gachibowli", 17.4401, 78.3489), ("Madhapur", 17.4483, 78.3915),
        ("Kukatpally", 17.4849, 78.4138), ("Secunderabad", 17.4399, 78.4983), ("Dilsukhnagar", 17.3688, 78.5247)]),
    ("Chennai", "Tamil Nadu", "tamil", [
        ("T. Nagar", 13.0418, 80.2341), ("Adyar", 13.0012, 80.2565), ("Anna Nagar", 13.0850, 80.2101),
        ("Velachery", 12.9815, 80.2180), ("Mylapore", 13.0368, 80.2676), ("Tambaram", 12.9249, 80.1000)]),
    ("Kolkata", "West Bengal", "bengal", [
        ("Salt Lake", 22.5867, 88.4171), ("Park Street", 22.5535, 88.3520), ("Ballygunge", 22.5276, 88.3640),
        ("New Town", 22.5958, 88.4795), ("Behala", 22.4986, 88.3104), ("Dum Dum", 22.6218, 88.4229)]),
    ("Pune", "Maharashtra", "maharashtra", [
        ("Kothrud", 18.5074, 73.8077), ("Baner", 18.5590, 73.7868), ("Viman Nagar", 18.5679, 73.9143),
        ("Hinjewadi", 18.5913, 73.7389), ("Koregaon Park", 18.5362, 73.8940), ("Hadapsar", 18.5089, 73.9260)]),
    ("Ahmedabad", "Gujarat", "gujarat", [
        ("Navrangpura", 23.0365, 72.5611), ("Satellite", 23.0300, 72.5170), ("Bodakdev", 23.0396, 72.5068),
        ("Maninagar", 22.9962, 72.6030), ("Vastrapur", 23.0383, 72.5290), ("Chandkheda", 23.1095, 72.5850)]),
    ("Jaipur", "Rajasthan", "north", [
        ("Malviya Nagar", 26.8549, 75.8243), ("Vaishali Nagar", 26.9115, 75.7432), ("C-Scheme", 26.9110, 75.8040),
        ("Mansarovar", 26.8682, 75.7618), ("Raja Park", 26.8977, 75.8295), ("Jagatpura", 26.8228, 75.8654)]),
    ("Lucknow", "Uttar Pradesh", "north", [
        ("Hazratganj", 26.8500, 80.9460), ("Gomti Nagar", 26.8560, 81.0080), ("Aliganj", 26.8936, 80.9429),
        ("Indira Nagar", 26.8790, 80.9970), ("Aminabad", 26.8467, 80.9294), ("Alambagh", 26.8145, 80.9060)]),
    ("Chandigarh", "Chandigarh", "north", [
        ("Sector 17", 30.7398, 76.7827), ("Sector 22", 30.7339, 76.7735), ("Sector 35", 30.7225, 76.7579),
        ("Sector 8", 30.7412, 76.8000), ("Manimajra", 30.7155, 76.8360), ("Sector 44", 30.7056, 76.7680)]),
    ("Noida", "Uttar Pradesh", "north", [
        ("Sector 18", 28.5700, 77.3260), ("Sector 62", 28.6270, 77.3650), ("Sector 50", 28.5710, 77.3640),
        ("Sector 137", 28.5110, 77.4040), ("Sector 76", 28.5660, 77.3860)]),
    ("Gurugram", "Haryana", "north", [
        ("DLF Phase 1", 28.4720, 77.0960), ("Sohna Road", 28.4210, 77.0410), ("Sector 56", 28.4240, 77.1010),
        ("MG Road", 28.4800, 77.0800), ("Sector 14", 28.4700, 77.0430), ("Golf Course Road", 28.4510, 77.0970)]),
    ("Dehradun", "Uttarakhand", "uttarakhand", [
        ("Rajpur Road", 30.3420, 78.0590), ("Clement Town", 30.2690, 78.0090), ("Prem Nagar", 30.3360, 77.9590),
        ("Ballupur", 30.3340, 78.0110), ("Dalanwala", 30.3170, 78.0500), ("Sahastradhara Road", 30.3460, 78.0800)]),
    ("Kochi", "Kerala", "kerala", [
        ("Kakkanad", 10.0159, 76.3419), ("Edappally", 10.0261, 76.3083), ("Fort Kochi", 9.9658, 76.2421),
        ("Kaloor", 9.9970, 76.2930), ("Vyttila", 9.9680, 76.3180), ("Panampilly Nagar", 9.9580, 76.2950)]),
    ("Indore", "Madhya Pradesh", "central", [
        ("Vijay Nagar", 22.7533, 75.8937), ("Palasia", 22.7240, 75.8840), ("Bhawarkua", 22.6930, 75.8670),
        ("Rajendra Nagar", 22.6780, 75.8270), ("Sapna Sangeeta", 22.7050, 75.8740)]),
    ("Bhopal", "Madhya Pradesh", "central", [
        ("Arera Colony", 23.2120, 77.4330), ("MP Nagar", 23.2330, 77.4340), ("Kolar Road", 23.1760, 77.4150),
        ("New Market", 23.2330, 77.4010), ("Shahpura", 23.1950, 77.4290), ("Bairagarh", 23.2770, 77.3380)]),
    ("Nagpur", "Maharashtra", "maharashtra", [
        ("Dharampeth", 21.1400, 79.0700), ("Sitabuldi", 21.1460, 79.0830), ("Manish Nagar", 21.0850, 79.0740),
        ("Sadar", 21.1600, 79.0830), ("Pratap Nagar", 21.1130, 79.0560), ("Wardhaman Nagar", 21.1530, 79.1310)]),
    ("Surat", "Gujarat", "gujarat", [
        ("Adajan", 21.1959, 72.7933), ("Vesu", 21.1420, 72.7710), ("Athwa", 21.1780, 72.8090),
        ("Piplod", 21.1590, 72.7740), ("Varachha", 21.2060, 72.8640), ("Katargam", 21.2290, 72.8290)]),
    ("Patna", "Bihar", "bihar", [
        ("Boring Road", 25.6160, 85.1150), ("Kankarbagh", 25.5970, 85.1600), ("Rajendra Nagar", 25.6050, 85.1590),
        ("Patliputra", 25.6260, 85.1000), ("Bailey Road", 25.6080, 85.0870), ("Gandhi Maidan", 25.6200, 85.1440)]),
    ("Bhubaneswar", "Odisha", "odisha", [
        ("Saheed Nagar", 20.2900, 85.8450), ("Patia", 20.3530, 85.8200), ("Jaydev Vihar", 20.3000, 85.8180),
        ("Khandagiri", 20.2580, 85.7800), ("Nayapalli", 20.2950, 85.8100), ("Old Town", 20.2380, 85.8350)]),
    ("Coimbatore", "Tamil Nadu", "tamil", [
        ("RS Puram", 11.0090, 76.9500), ("Gandhipuram", 11.0180, 76.9690), ("Peelamedu", 11.0270, 77.0270),
        ("Saibaba Colony", 11.0240, 76.9440), ("Race Course", 10.9990, 76.9800), ("Saravanampatti", 11.0780, 77.0010)]),
    ("Visakhapatnam", "Andhra Pradesh", "telugu", [
        ("MVP Colony", 17.7410, 83.3360), ("Dwaraka Nagar", 17.7290, 83.3080), ("Gajuwaka", 17.6900, 83.2100),
        ("Madhurawada", 17.8100, 83.3610), ("Siripuram", 17.7200, 83.3180), ("Rushikonda", 17.7820, 83.3850)]),
]

# ---------------------------------------------------------------------------
# What teachers teach: category name -> [(class title, qualification, hourly INR range, tags)]
# Category names must match seed_categories().
# ---------------------------------------------------------------------------
SUBJECTS = {
    "Music": [
        ("Guitar Lessons", "Trinity Grade 8, Guitar", (400, 1200), ["Guitar", "Chords", "Fingerstyle"]),
        ("Hindustani Classical Vocals", "Sangeet Visharad", (500, 1500), ["Vocals", "Ragas", "Harmonium"]),
        ("Piano & Keyboard", "ABRSM Grade 7, Piano", (500, 1500), ["Piano", "Music Theory", "Sight Reading"]),
        ("Tabla Classes", "Sangeet Prabhakar, Tabla", (400, 1000), ["Tabla", "Taal", "Rhythm"]),
        ("Western Vocals & Singing", "Rockschool Vocals Grade 6", (500, 1400), ["Vocals", "Breath Control", "Pitch"]),
        ("Carnatic Violin", "Diploma in Carnatic Music", (500, 1300), ["Violin", "Carnatic", "Varnams"]),
    ],
    "Dance": [
        ("Kathak", "Nritya Visharad, Kathak", (500, 1400), ["Kathak", "Tatkar", "Abhinaya"]),
        ("Bharatanatyam", "Diploma in Bharatanatyam", (500, 1500), ["Bharatanatyam", "Adavus", "Mudras"]),
        ("Bollywood Dance", "Certified Dance Instructor", (400, 1000), ["Bollywood", "Choreography", "Wedding Dance"]),
        ("Hip-hop Dance", "Street Dance Instructor", (400, 1100), ["Hip-hop", "Popping", "Freestyle"]),
        ("Salsa & Bachata", "Certified Latin Dance Coach", (600, 1500), ["Salsa", "Bachata", "Partner Work"]),
    ],
    "Photography": [
        ("DSLR Photography Basics", "Diploma in Photography", (600, 1800), ["DSLR", "Composition", "Lighting"]),
        ("Portrait Photography", "Professional Photographer", (800, 2000), ["Portraits", "Studio Lighting", "Posing"]),
        ("Video Editing with Premiere Pro", "Adobe Certified Professional", (600, 1600), ["Premiere Pro", "Color Grading", "Reels"]),
        ("Mobile Photography", "Content Creator & Photographer", (400, 900), ["Mobile Photography", "Lightroom", "Instagram"]),
    ],
    "Art & Craft": [
        ("Sketching & Drawing", "BFA, Fine Arts", (400, 1000), ["Sketching", "Shading", "Perspective"]),
        ("Watercolour & Acrylic Painting", "MFA, Painting", (500, 1300), ["Watercolour", "Acrylic", "Landscapes"]),
        ("Madhubani & Folk Art", "Folk Art Practitioner", (400, 1000), ["Madhubani", "Warli", "Folk Art"]),
        ("Pottery & Clay Modelling", "Studio Potter", (700, 1800), ["Pottery", "Wheel Throwing", "Glazing"]),
        ("Calligraphy", "Certified Calligraphy Artist", (400, 1000), ["Calligraphy", "Brush Lettering", "Hand Lettering"]),
    ],
    "Fitness & Yoga": [
        ("Hatha Yoga", "RYT-200, Yoga Alliance", (400, 1200), ["Hatha Yoga", "Pranayama", "Flexibility"]),
        ("Power Yoga", "RYT-500, Yoga Alliance", (500, 1400), ["Power Yoga", "Core Strength", "Vinyasa"]),
        ("Personal Training", "ACE Certified Personal Trainer", (600, 1800), ["Strength Training", "Fat Loss", "Mobility"]),
        ("Zumba Fitness", "Licensed Zumba Instructor", (300, 900), ["Zumba", "Cardio", "Dance Fitness"]),
        ("Meditation & Mindfulness", "Certified Meditation Teacher", (400, 1000), ["Meditation", "Breathwork", "Stress Relief"]),
    ],
    "Cooking": [
        ("North Indian Cooking", "Hotel Management Graduate", (500, 1400), ["North Indian", "Curries", "Tandoor"]),
        ("Baking & Desserts", "Diploma in Bakery & Patisserie", (600, 1600), ["Baking", "Cakes", "Eggless Desserts"]),
        ("South Indian Cuisine", "Home Chef & Food Blogger", (400, 1100), ["South Indian", "Dosa", "Chettinad"]),
        ("Healthy Meal Prep", "Certified Nutrition Coach", (500, 1300), ["Meal Prep", "Nutrition", "Millets"]),
    ],
    "Technology": [
        ("Python Programming", "B.Tech, Computer Science", (600, 2000), ["Python", "Data Structures", "Automation"]),
        ("Full-Stack Web Development", "Senior Software Engineer", (800, 2500), ["JavaScript", "React", "Node.js"]),
        ("Data Science & Machine Learning", "M.Tech, Data Science", (1000, 3000), ["Machine Learning", "Pandas", "SQL"]),
        ("Excel & Power BI", "Microsoft Certified Data Analyst", (500, 1500), ["Excel", "Power BI", "Dashboards"]),
        ("Coding for Kids (Scratch)", "B.E., Computer Engineering", (400, 1000), ["Scratch", "Logic", "Games"]),
    ],
    "Languages": [
        ("Spoken English", "CELTA Certified", (400, 1200), ["Spoken English", "Fluency", "Pronunciation"]),
        ("IELTS Preparation", "IELTS Band 8.5, Trainer", (700, 2000), ["IELTS", "Writing", "Speaking"]),
        ("French Language", "DELF B2, Alliance Française", (600, 1600), ["French", "DELF", "Grammar"]),
        ("German Language", "Goethe-Zertifikat B2", (700, 1800), ["German", "Goethe A1-B1", "Grammar"]),
        ("Japanese Language", "JLPT N2", (700, 1800), ["Japanese", "JLPT", "Kanji"]),
    ],
    "Academic Tuition": [
        ("Maths Tuition (Class 8-12)", "M.Sc, Mathematics", (500, 1500), ["Mathematics", "CBSE", "Board Exams"]),
        ("Physics for JEE & NEET", "IIT Alumnus, B.Tech", (800, 2500), ["Physics", "JEE", "NEET"]),
        ("Chemistry Tuition", "M.Sc, Chemistry", (600, 1800), ["Chemistry", "Organic", "CBSE"]),
        ("Biology for NEET", "M.Sc, Zoology", (700, 2000), ["Biology", "NEET", "Botany"]),
        ("Accountancy & Economics", "Chartered Accountant", (600, 1600), ["Accountancy", "Economics", "Class 11-12"]),
    ],
    "Design": [
        ("Graphic Design", "B.Des, Communication Design", (600, 1800), ["Photoshop", "Illustrator", "Branding"]),
        ("UI/UX Design with Figma", "Product Designer", (800, 2500), ["Figma", "UX Research", "Prototyping"]),
        ("Interior Design Basics", "Diploma in Interior Design", (700, 2000), ["Interior Design", "AutoCAD", "Space Planning"]),
    ],
    "Professional Skills": [
        ("Public Speaking", "Toastmasters DTM", (600, 1800), ["Public Speaking", "Presentation", "Confidence"]),
        ("Interview Preparation", "HR Professional, MBA", (700, 2000), ["Interviews", "Resume", "Communication"]),
        ("Digital Marketing", "Google Ads Certified", (600, 1800), ["SEO", "Google Ads", "Social Media"]),
    ],
}
# How often each category appears (roughly matches demand in Indian cities).
CATEGORY_WEIGHTS = {
    "Music": 14, "Dance": 10, "Photography": 6, "Art & Craft": 8, "Fitness & Yoga": 12, "Cooking": 6,
    "Technology": 13, "Languages": 10, "Academic Tuition": 14, "Design": 4, "Professional Skills": 3,
}

LEVELS = ["beginner", "intermediate", "advanced", "all_levels"]

BIO_OPENERS = [
    "I have been teaching {subject} for {exp} years from my studio in {area}.",
    "{exp} years of teaching {subject} to students of every age around {area}, {city}.",
    "Based in {area}, I teach {subject} with a patient, step-by-step approach.",
    "I started teaching {subject} {exp} years ago and still enjoy every first class.",
    "Teaching {subject} in {city} for {exp} years, one-on-one and in small batches.",
]
BIO_CLOSERS = [
    "Every student gets a plan built around their own goals.",
    "Classes are practical and I share notes and practice material after each session.",
    "I keep batches small so everyone gets personal attention.",
    "A free trial class is available so you can see if my style suits you.",
    "I prepare students for exams, performances and everyday confidence alike.",
    "Weekend and evening slots are available for working professionals.",
]
LISTING_DESCRIPTIONS = [
    "Structured {title_l} sessions covering fundamentals first, then building up with regular practice and feedback.",
    "Personalised {title_l} classes. We start with an assessment and set clear monthly goals.",
    "Hands-on {title_l} for {level_l} learners, with practice material and progress check-ins.",
    "Learn {title_l} at your own pace. Small batches or one-on-one, in {area} or online.",
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _rating(rng: random.Random) -> tuple[Decimal | None, int, int]:
    """(rating, reviews_count, experience_years), skewed like real marketplaces."""
    exp = max(1, min(25, int(rng.triangular(1, 22, 6))))
    if rng.random() < 0.08:  # brand-new teachers without reviews yet
        return None, 0, max(1, exp // 3)
    value = round(rng.triangular(3.6, 5.0, 4.7), 1)
    reviews = max(1, int(exp * rng.uniform(1.5, 11)))
    return Decimal(str(value)), reviews, exp


def build_city_teachers(city: tuple, per_city: int, categories: dict[str, CategoryModel],
                        roles: list[RoleModel]) -> list[UserModel]:
    name, state, region, localities = city
    rng = random.Random(f"{BASE_SEED}-{name}")
    first_names, last_names = NAMES[region]
    cat_names = list(CATEGORY_WEIGHTS)
    cat_weights = [CATEGORY_WEIGHTS[c] for c in cat_names]
    now = datetime.now(timezone.utc)
    used_names: set[str] = set()
    users: list[UserModel] = []

    for i in range(per_city):
        while True:
            full_name = f"{rng.choice(first_names)} {rng.choice(last_names)}"
            if full_name not in used_names:
                used_names.add(full_name)
                break
        first, last = full_name.split(" ", 1)
        email = f"{_slug(first)}.{_slug(last)}.{_slug(name)}{i + 1:02d}@{SEED_EMAIL_DOMAIN}"

        area, a_lat, a_lng = rng.choice(localities)
        # Spread teachers ~0-1.5 km around the locality centre.
        lat = round(a_lat + rng.uniform(-0.012, 0.012), 6)
        lng = round(a_lng + rng.uniform(-0.012, 0.012), 6)

        category_name = rng.choices(cat_names, weights=cat_weights)[0]
        subjects = rng.sample(SUBJECTS[category_name], k=min(len(SUBJECTS[category_name]),
                                                              2 if rng.random() < 0.35 else 1))
        title, qualification, (lo, hi), tags = subjects[0]
        rating, reviews, exp = _rating(rng)
        # Experienced, well-reviewed teachers charge more.
        price_bias = min(1.0, exp / 18) * 0.6 + rng.random() * 0.4
        mode = rng.choices(["both", "offline", "online"], weights=[45, 35, 20])[0]
        created = now - timedelta(days=rng.randint(5, 540), minutes=rng.randint(0, 1440))

        bio = " ".join([
            rng.choice(BIO_OPENERS).format(subject=title, exp=exp, area=area, city=name),
            rng.choice(BIO_CLOSERS),
        ])
        profile = TeacherProfileModel(
            bio=bio,
            qualification=qualification,
            skills=list(dict.fromkeys(tags + [t for s in subjects[1:] for t in s[3]]))[:5],
            experience_years=exp,
            city=name,
            state=state,
            latitude=lat,
            longitude=lng,
            google_map_link=f"https://www.google.com/maps?q={lat},{lng}",
            teaching_mode=mode,
            gender=gender_of(first),
            is_verified=rating is not None and rng.random() < 0.7,
            rating=rating,
            reviews_count=reviews,
            created_at=created,
            updated_at=created,
        )

        listings = []
        for s_title, _q, (s_lo, s_hi), _tags in subjects:
            raw = s_lo + (s_hi - s_lo) * price_bias
            level = rng.choice(LEVELS)
            listings.append(SkillListingModel(
                category_id=categories[category_name].id,
                title=s_title,
                description=rng.choice(LISTING_DESCRIPTIONS).format(
                    title_l=s_title, level_l=level.replace("_", " "), area=area),
                level=level,
                price_amount=Decimal(int(round(raw / 50.0) * 50)),
                currency="INR",
                price_unit="hour",
                teaching_mode=mode,
                city=name,
                area=area,
                status="published",
                created_at=created,
                updated_at=created,
            ))

        user = UserModel(
            name=full_name,
            email=email,
            password_hash=NO_LOGIN_PASSWORD_HASH,
            is_active=True,
            is_email_verified=True,
            created_at=created,
            updated_at=created,
        )
        user.teacher_profile = profile
        user.skill_listings = listings
        user.user_roles = [UserRoleModel(role_id=r.id) for r in roles]
        users.append(user)
    return users


def delete_seeded(db) -> int:
    seeded = db.query(UserModel).filter(UserModel.email.like(f"%@{SEED_EMAIL_DOMAIN}")).all()
    ids = [u.id for u in seeded]
    if not ids:
        return 0
    # Enquiries real students sent to demo teachers would block the delete.
    db.query(LearningRequestModel).filter(
        (LearningRequestModel.teacher_id.in_(ids)) | (LearningRequestModel.student_id.in_(ids))
    ).delete(synchronize_session=False)
    for u in seeded:
        db.delete(u)  # cascades to profile, roles and listings
    db.commit()
    return len(ids)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-city", type=int, default=30, help="teachers per city (default 30)")
    parser.add_argument("--dry-run", action="store_true", help="show what would be created; writes no teachers")
    parser.add_argument("--reset", action="store_true", help="delete seeded teachers before seeding")
    parser.add_argument("--delete", action="store_true", help="only delete seeded teachers")
    args = parser.parse_args()

    engine = get_engine()
    print(f"Database: {engine.url.render_as_string(hide_password=True)}")
    columns = {c["name"] for c in inspect(engine).get_columns("teacher_profile_table")}
    if "rating" not in columns:
        sys.exit("teacher_profile_table has no 'rating' column. Run `alembic upgrade head` first.")

    db = get_session()()
    try:
        if args.delete or args.reset:
            if args.dry_run:
                n = db.query(UserModel).filter(UserModel.email.like(f"%@{SEED_EMAIL_DOMAIN}")).count()
                print(f"[dry-run] would delete {n} seeded teachers")
            else:
                print(f"Deleted {delete_seeded(db)} seeded teachers")
            if args.delete:
                return

        seed_categories(db)
        roles = []
        for role_name in ("student", "teacher"):
            role = db.query(RoleModel).filter(RoleModel.name == role_name).first()
            if role is None:
                role = RoleModel(name=role_name)
                db.add(role)
            roles.append(role)
        db.flush()
        categories = {c.name: c for c in db.query(CategoryModel).all()}

        existing = {
            e for (e,) in db.query(UserModel.email).filter(UserModel.email.like(f"%@{SEED_EMAIL_DOMAIN}"))
        }
        total_new = 0
        backfilled = 0
        for city in CITIES:
            built = build_city_teachers(city, args.per_city, categories, roles)
            users = [u for u in built if u.email not in existing]
            # Teachers seeded before genders existed: fill theirs in.
            for u in built:
                if u.email in existing and not args.dry_run:
                    backfilled += (
                        db.query(TeacherProfileModel)
                        .filter(
                            TeacherProfileModel.user_id.in_(
                                db.query(UserModel.id).filter(UserModel.email == u.email)
                            ),
                            TeacherProfileModel.gender.is_(None),
                        )
                        .update({"gender": u.teacher_profile.gender}, synchronize_session=False)
                    )
            total_new += len(users)
            if args.dry_run:
                print(f"[dry-run] {city[0]:<14} +{len(users)}")
                continue
            # Build objects without autoflush pulling half-made rows into the session.
            with db.no_autoflush:
                db.add_all(users)
            db.commit()
            print(f"{city[0]:<14} +{len(users)}")
        if args.dry_run:
            db.rollback()
        if backfilled:
            db.commit()
            print(f"Set gender on {backfilled} previously seeded teachers.")
        print(f"{'Would create' if args.dry_run else 'Created'} {total_new} teachers "
              f"across {len(CITIES)} cities.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
