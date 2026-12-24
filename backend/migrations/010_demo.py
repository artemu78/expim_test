from yoyo import step

__depends__ = {'009_imports'}

steps = [
    step('CREATE TABLE demo_datasets (name TEXT PRIMARY KEY)', 'DROP TABLE demo_datasets'),
]
