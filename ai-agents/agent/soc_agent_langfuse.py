def sum_digits(number):
	result = ''
	for i in str(number):
		result += i
	result = result[-1] + ' ' + result[:-1]
	x,y = result.split(' ')
	return eval(x+y)
# print(sum_digits(-88))